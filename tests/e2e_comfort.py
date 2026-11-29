"""End-to-End-Test 2.1.0 (Komfortfunktionen: Merkliste, Erinnerungen, Stummschalten mit Dauer, Ungelesen-Marke, Status mit Ablauf). Dev-Server :8080."""
import sys, json, subprocess, uuid, time, datetime
sys.path.insert(0, '/tmp/dev')
from drive import *
RUN = uuid.uuid4().hex[:6]
def sql(q): return subprocess.run(['mysql','-N','-B','messenger_test','-e',q],capture_output=True,text=True).stdout.strip()
def login(email, pw):
    op, cj = make(); s, h, _ = req(op, 'GET', '/login'); t = csrf(h)
    s, h, _ = req(op, 'POST', '/login', {'email': email, 'password': pw, '_csrf': t}); assert s == 302, (email, s)
    s, h, _ = req(op, 'GET', '/api/bootstrap', headers={'Accept': 'application/json'}); return op, json.loads(h)
def api(op, b, method, path, data=None):
    hd = {'X-CSRF-Token': b['csrf'], 'Accept': 'application/json', 'Content-Type': 'application/json'}
    s, h, _ = req(op, method, path, raw=json.dumps(data).encode() if data is not None else None, headers=hd)
    try: j = json.loads(h)
    except Exception: j = h
    return s, j
ok = True
def chk(n, c, i=''):
    global ok; ok &= bool(c); print(('PASS ' if c else 'FAIL ') + n, '' if c else i)
def iso(sec): return (datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(seconds=sec)).strftime('%Y-%m-%dT%H:%M:%SZ')

sql('delete from rate_limits')
A, ba = login('anna@muster.ch', 'Sehr-sicher-2026!'); B, bb = login('bob@muster.ch', 'Bob-Passwort-2026!')
cid = next(c['id'] for c in ba['conversations'] if c['type'] == 'direct' and c.get('other', {}).get('username') == 'bob') if any(c['type'] == 'direct' for c in ba['conversations']) else None
if cid is None:
    s, j = api(A, ba, 'POST', '/api/conversations/direct', {'user_id': bb['me']['id']}); cid = j['conversation']['id']
def send(op, b, text):
    s, j = api(op, b, 'POST', f'/api/conversations/{cid}/messages', {'body': text, 'client_uid': uuid.uuid4().hex}); assert s == 201, (s, j); return j['message']
def conv(op, b):
    s, j = api(op, b, 'GET', f'/api/conversations/{cid}'); return j['conversation'] if 'conversation' in j else j
def my_conv(op):
    s, h, _ = req(op, 'GET', '/api/bootstrap', headers={'Accept': 'application/json'}); return next(c for c in json.loads(h)['conversations'] if c['id'] == cid)

# ---------------------------------------------------------------- Merkliste
m1 = send(A, ba, f'Merken {RUN} eins'); m2 = send(A, ba, f'Merken {RUN} zwei')
s, j = api(B, bb, 'PUT', f"/api/messages/{m1['id']}/bookmark"); chk('Nachricht merken', s == 201 and j['bookmarked'] is True, (s, j))
s, j = api(B, bb, 'PUT', f"/api/messages/{m1['id']}/bookmark"); chk('Erneut merken ist unschädlich', s == 201)
s, j = api(B, bb, 'PUT', f"/api/messages/{m2['id']}/bookmark")
s, j = api(B, bb, 'GET', '/api/bookmarks'); ids = [b['message_id'] for b in j['bookmarks']]
chk('Merkliste: beide, neueste Markierung zuerst', ids[:2] == [m2['id'], m1['id']], ids)
chk('Merkliste: Vorschau und Absender', j['bookmarks'][1]['preview'].startswith('Merken') and j['bookmarks'][1]['sender_name'] == 'Anna Admin' and j['bookmarks'][1]['conversation_id'] == cid, j['bookmarks'][:2])
s, j = api(A, ba, 'GET', '/api/bookmarks'); chk('Merkliste ist privat (Anna sieht nichts)', all(b['message_id'] not in (m1['id'], m2['id']) for b in j['bookmarks']))
s, j = api(B, bb, 'GET', f'/api/conversations/{cid}/messages?limit=10'); fl = {m['id']: m for m in j['messages']}
chk('Nachrichten tragen «bookmarked» je Person', fl[m1['id']]['bookmarked'] is True)
s, j = api(A, ba, 'GET', f'/api/conversations/{cid}/messages?limit=10'); chk('…und nur für die Person selbst', {m['id']: m for m in j['messages']}[m1['id']]['bookmarked'] is False)
s, j = api(B, bb, 'DELETE', f"/api/messages/{m1['id']}/bookmark"); chk('Merkung entfernen', s == 200 and j['bookmarked'] is False)
s, j = api(B, bb, 'GET', '/api/bookmarks'); chk('Entfernte Merkung ist weg', m1['id'] not in [b['message_id'] for b in j['bookmarks']])
# Zugriffsschutz: Dritte dürfen weder merken noch erinnern
s, h, _ = req(A, 'GET', '/admin/users'); t = csrf(h)
req(A, 'POST', '/admin/users/create', {'_csrf': t, 'display_name': 'Dora Dritte', 'email': f'dora{RUN}@muster.ch', 'password': 'Dora-Passwort-2026!', 'role': 'member'})
D, bd = login(f'dora{RUN}@muster.ch', 'Dora-Passwort-2026!')
s, j = api(D, bd, 'PUT', f"/api/messages/{m2['id']}/bookmark"); chk('Fremde Nachricht merken: 404', s == 404, s)
s, j = api(D, bd, 'PUT', f"/api/messages/{m2['id']}/reminder", {'remind_at': iso(3600)}); chk('Für fremde Nachricht erinnern: 404', s == 404, s)
# Gelöschte Nachrichten
m3 = send(A, ba, f'Weg {RUN}'); api(B, bb, 'PUT', f"/api/messages/{m3['id']}/bookmark"); api(A, ba, 'DELETE', f"/api/messages/{m3['id']}")
s, j = api(B, bb, 'GET', '/api/bookmarks'); chk('Gelöschte Nachricht verschwindet aus der Merkliste', m3['id'] not in [b['message_id'] for b in j['bookmarks']])
s, j = api(B, bb, 'PUT', f"/api/messages/{m3['id']}/bookmark"); chk('Gelöschte Nachricht lässt sich nicht merken', s == 422, s)

# -------------------------------------------------------------- Erinnerungen
m4 = send(A, ba, f'Erinnern {RUN}')
s, j = api(B, bb, 'PUT', f"/api/messages/{m4['id']}/reminder", {'remind_at': iso(-60)}); chk('Zeitpunkt in der Vergangenheit: 422', s == 422, s)
s, j = api(B, bb, 'PUT', f"/api/messages/{m4['id']}/reminder", {'remind_at': iso(86400 * 400)}); chk('Mehr als ein Jahr: 422', s == 422, s)
s, j = api(B, bb, 'PUT', f"/api/messages/{m4['id']}/reminder", {'remind_at': 'morgen'}); chk('Ungültige Angabe: 422', s == 422, s)
s, j = api(B, bb, 'PUT', f"/api/messages/{m4['id']}/reminder", {'remind_at': iso(7200)}); chk('Erinnerung setzen', s == 201 and j['reminder']['message_id'] == m4['id'], (s, j))
s, j = api(B, bb, 'GET', '/api/reminders'); chk('Erinnerungsliste', [r['message_id'] for r in j['reminders']] == [m4['id']] and j['reminders'][0]['preview'].startswith('Erinnern'), j)
s, j = api(B, bb, 'GET', f'/api/conversations/{cid}/messages?limit=10'); chk('Nachricht trägt reminder_at', {m['id']: m for m in j['messages']}[m4['id']]['reminder_at'] is not None)
s, j = api(A, ba, 'GET', f'/api/conversations/{cid}/messages?limit=10'); chk('…nur für die Person selbst', {m['id']: m for m in j['messages']}[m4['id']]['reminder_at'] is None)
s, j = api(B, bb, 'PUT', f"/api/messages/{m4['id']}/reminder", {'remind_at': iso(10800)}); chk('Ändern ersetzt die Erinnerung', s == 201 and sql(f"select count(*) from message_reminders where user_id={bb['me']['id']} and message_id={m4['id']}") == '1')
s, j = api(B, bb, 'GET', '/api/poll?cursor=' + str(bb['cursor'])); before = j['notifications_unread']
s, j = api(B, bb, 'GET', '/api/poll?cursor=' + str(bb['cursor'])); chk('Noch nicht fällig: keine Benachrichtigung', j['notifications_unread'] == before, j.get('notifications_unread'))
sql(f"update message_reminders set remind_at = date_sub(utc_timestamp(), interval 1 minute) where user_id={bb['me']['id']} and message_id={m4['id']}")
s, j = api(B, bb, 'GET', '/api/poll?cursor=' + str(bb['cursor'])); chk('Fällig: Benachrichtigung beim nächsten Abruf', j['notifications_unread'] == before + 1, (before, j.get('notifications_unread')))
s, j = api(B, bb, 'GET', '/api/notifications'); n = j['notifications'][0]
chk('Benachrichtigung vom Typ «reminder» mit Link zur Nachricht', n['type'] == 'reminder' and n['message_id'] == m4['id'] and n['conversation_id'] == cid and n['text'].startswith('Erinnerung: Anna Admin'), n)
s, j = api(B, bb, 'GET', '/api/reminders'); chk('Zugestellte Erinnerung ist nicht mehr offen', j['reminders'] == [])
s, j = api(B, bb, 'GET', '/api/poll?cursor=' + str(bb['cursor'])); chk('Nicht doppelt zugestellt', j['notifications_unread'] == before + 1)
# Sammellauf für Personen, die nicht abrufen (Anna wird erinnert, während nur Bob abruft)
m5 = send(B, bb, f'Anna erinnern {RUN}')
s, j = api(A, ba, 'PUT', f"/api/messages/{m5['id']}/reminder", {'remind_at': iso(3600)})
sql(f"update message_reminders set remind_at = date_sub(utc_timestamp(), interval 1 minute) where user_id={ba['me']['id']} and message_id={m5['id']}")
sql("update system_settings set v='0' where k='last_reminder_sweep'")
api(B, bb, 'GET', '/api/poll?cursor=' + str(bb['cursor'])); time.sleep(1)
chk('Sammellauf stellt Erinnerungen anderer Personen zu', sql(f"select count(*) from notifications where user_id={ba['me']['id']} and type='reminder' and message_id={m5['id']}") == '1')
# Abbrechen und Löschen
m6 = send(A, ba, f'Abbrechen {RUN}'); api(B, bb, 'PUT', f"/api/messages/{m6['id']}/reminder", {'remind_at': iso(3600)})
s, j = api(B, bb, 'DELETE', f"/api/messages/{m6['id']}/reminder"); s2, j2 = api(B, bb, 'GET', '/api/reminders'); chk('Erinnerung abbrechen', s == 200 and m6['id'] not in [r['message_id'] for r in j2['reminders']])
m7 = send(A, ba, f'Gelöscht {RUN}'); api(B, bb, 'PUT', f"/api/messages/{m7['id']}/reminder", {'remind_at': iso(3600)}); api(A, ba, 'DELETE', f"/api/messages/{m7['id']}")
s, j2 = api(B, bb, 'GET', '/api/reminders'); chk('Gelöschte Nachricht: Erinnerung entfällt', m7['id'] not in [r['message_id'] for r in j2['reminders']])

# --------------------------------------------------- Stummschalten mit Dauer
s, j = api(B, bb, 'PATCH', f'/api/conversations/{cid}/prefs', {'muted': True, 'mute_until': iso(-30)}); chk('Stummschalten bis Vergangenheit: 422', s == 422, s)
s, j = api(B, bb, 'PATCH', f'/api/conversations/{cid}/prefs', {'muted': True, 'mute_until': iso(86400 * 400)}); chk('Stummschalten über ein Jahr: 422', s == 422, s)
s, j = api(B, bb, 'PATCH', f'/api/conversations/{cid}/prefs', {'muted': True, 'mute_until': iso(3600)}); c = j['conversation']
chk('Stumm für eine Stunde', c['muted'] is True and c['muted_until'] is not None, c)
n0 = int(sql(f"select count(*) from notifications where user_id={bb['me']['id']} and type='message' and conversation_id={cid}"))
send(A, ba, f'Still {RUN}')
chk('Während der Stummschaltung keine Benachrichtigung', int(sql(f"select count(*) from notifications where user_id={bb['me']['id']} and type='message' and conversation_id={cid}")) == n0)
sql(f"update conversation_members set muted_until = date_sub(utc_timestamp(), interval 1 minute) where user_id={bb['me']['id']} and conversation_id={cid}")
sql(f"update notifications set read_at = utc_timestamp() where user_id={bb['me']['id']} and conversation_id={cid} and type='message'")
send(A, ba, f'Wieder laut {RUN}')
chk('Nach Ablauf wieder Benachrichtigungen', int(sql(f"select count(*) from notifications where user_id={bb['me']['id']} and type='message' and conversation_id={cid} and read_at is null")) == 1)
c = my_conv(B); chk('Abgelaufene Stummschaltung ist aufgehoben', c['muted'] is False and c['muted_until'] is None, c)
s, j = api(B, bb, 'PATCH', f'/api/conversations/{cid}/prefs', {'muted': True}); chk('Unbefristet stumm: kein Ablaufzeitpunkt', j['conversation']['muted'] is True and j['conversation']['muted_until'] is None)
s, j = api(B, bb, 'PATCH', f'/api/conversations/{cid}/prefs', {'muted': True, 'mute_until': iso(3600)}); s, j = api(B, bb, 'PATCH', f'/api/conversations/{cid}/prefs', {'muted': False})
chk('Aufheben löscht den Zeitpunkt', j['conversation']['muted'] is False and j['conversation']['muted_until'] is None)
s, j = api(B, bb, 'PATCH', f'/api/conversations/{cid}/prefs', {'pinned': True}); s, j = api(B, bb, 'PATCH', f'/api/conversations/{cid}/prefs', {'pinned': False}); chk('Andere Einstellungen unberührt', j['conversation']['pinned'] is False)

# ------------------------------------------------------------- Ungelesen-Marke
s, j = api(B, bb, 'POST', f'/api/conversations/{cid}/read', {}); c = my_conv(B); chk('Ausgangslage: alles gelesen', c['unread'] == 0, c['unread'])
s, j = api(B, bb, 'POST', f'/api/conversations/{cid}/unread', {}); c = j['conversation']
chk('Als ungelesen markieren: genau die letzte fremde Nachricht', s == 200 and c['unread'] == 1, (s, c['unread']))
s, j = api(B, bb, 'POST', f'/api/conversations/{cid}/read', {}); first = send(A, ba, f'Ab hier {RUN}'); later = send(A, ba, f'Danach {RUN}'); send(B, bb, f'Eigene {RUN}')
s, j = api(B, bb, 'POST', f'/api/conversations/{cid}/read', {}); s, j = api(B, bb, 'POST', f'/api/conversations/{cid}/unread', {'message_id': first['id']}); c = j['conversation']
chk('Ab einer Nachricht: diese und alle späteren fremden', s == 200 and c['unread'] == 2 and c['last_read_message_id'] == first['id'] - 1, (s, c['unread'], c['last_read_message_id']))
s, j = api(B, bb, 'POST', f'/api/conversations/{cid}/read', {}); own = send(B, bb, f'Meine {RUN}')
s, j = api(B, bb, 'POST', f'/api/conversations/{cid}/unread', {'message_id': own['id']}); chk('Eigene Nachricht lässt sich nicht als ungelesen markieren', s == 422, s)
s, j = api(B, bb, 'POST', f'/api/conversations/{cid}/unread', {'message_id': 99999999}); chk('Unbekannte Nachricht: 422', s == 422, s)
s, j = api(D, bd, 'POST', f'/api/conversations/{cid}/unread', {}); chk('Fremde Unterhaltung: 404', s == 404, s)
notes = next(c['id'] for c in bb['conversations'] if c['type'] == 'notes')
s, j = api(B, bb, 'POST', f'/api/conversations/{notes}/unread', {}); chk('Notizen ohne fremde Nachrichten: 422', s == 422, s)

# --------------------------------------------------------- Status mit Ablauf
s, j = api(A, ba, 'PATCH', '/api/me', {'status_message': 'In Besprechung', 'status_until': iso(-10)}); chk('Status bis Vergangenheit: 422', s == 422, s)
s, j = api(A, ba, 'PATCH', '/api/me', {'status_message': 'In Besprechung', 'status_until': iso(3600)}); me = j['me']
chk('Status mit Ablauf gesetzt', me['status_message'] == 'In Besprechung' and me['status_until'] is not None, me)
s, j = api(B, bb, 'GET', '/api/users?q=anna'); u = next(x for x in j['users'] if x['username'] == 'anna'); chk('Andere sehen den Status', u['status_message'] == 'In Besprechung', u)
sql(f"update users set status_until = date_sub(utc_timestamp(), interval 1 minute) where id={ba['me']['id']}")
s, j = api(B, bb, 'GET', '/api/users?q=anna'); u = next(x for x in j['users'] if x['username'] == 'anna'); chk('Abgelaufen: für andere unsichtbar', u['status_message'] == '', u)
A, ba = login('anna@muster.ch', 'Sehr-sicher-2026!'); chk('Abgelaufen: auch für sich selbst weg', ba['me']['status_message'] == '' and ba['me']['status_until'] is None, ba['me'])
s, j = api(A, ba, 'PATCH', '/api/me', {'status_message': 'Dauerhaft'}); chk('Ohne Ablauf bleibt der Status', j['me']['status_message'] == 'Dauerhaft' and j['me']['status_until'] is None)
s, j = api(A, ba, 'PATCH', '/api/me', {'status_message': 'Kurz', 'status_until': iso(600)}); s, j = api(A, ba, 'PATCH', '/api/me', {'status_message': 'Dauerhaft'}); chk('Neue Meldung ohne Ablauf löscht den alten Ablauf', j['me']['status_until'] is None)
s, j = api(A, ba, 'PATCH', '/api/me', {'status_message': ''}); chk('Leerer Status entfernt alles', j['me']['status_message'] == '' and j['me']['status_until'] is None)

# --------------------------------------------------------------- Aufräumen
sql(f"delete from users where email='dora{RUN}@muster.ch'")
print('ALLES OK' if ok else 'FEHLER'); sys.exit(0 if ok else 1)
