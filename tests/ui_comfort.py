"""UI-Test 2.1.0: Merkliste, Erinnerungen, Stummschalten mit Dauer, Ungelesen-Marke, Status mit Ablauf (Chromium). Dev-Server :8080, Konten anna/bob."""
import subprocess, sys, time, uuid
from playwright.sync_api import sync_playwright
def sql(q): return subprocess.run(['mysql','-N','-B','messenger_test','-e',q],capture_output=True,text=True).stdout.strip()
ok = True; errs = []
def chk(n, c, i=''):
    global ok; ok &= bool(c); print(('PASS ' if c else 'FAIL ') + n, '' if c else i)
B = 'http://localhost:8080'; RUN = uuid.uuid4().hex[:6]
sql('delete from rate_limits'); sql("delete from message_bookmarks"); sql("delete from message_reminders")
def login(ctx, email, pw):
    pg = ctx.new_page(); pg.on('pageerror', lambda e: errs.append(str(e)))
    pg.goto(B + '/login'); pg.fill('input[name=email]', email); pg.fill('input[name=password]', pw); pg.click('button[type=submit]'); pg.wait_for_url(B + '/'); pg.wait_for_selector('#sidebar'); return pg
DIRECT = sql("select c.id from conversations c join conversation_members a on a.conversation_id=c.id join users ua on ua.id=a.user_id and ua.email='anna@muster.ch' join conversation_members b on b.conversation_id=c.id join users ub on ub.id=b.user_id and ub.email='bob@muster.ch' where c.type='direct' order by c.id limit 1")
def open_chat(pg):
    pg.locator('#sidebar [data-cid="' + DIRECT + '"]').first.click(); pg.wait_for_selector('#composer-input'); pg.wait_for_timeout(400)
def send(pg, text):
    pg.fill('#composer-input', text); pg.keyboard.press('Enter'); pg.wait_for_selector(f'#message-list >> text={text}', timeout=10000); pg.wait_for_timeout(1000)
def menu_item(pg, label): pg.locator('[role=menu] >> text=' + label).first.dispatch_event('click')
def msg_menu(pg, text):
    row = pg.locator('#message-list [data-mid]', has_text=text).first; t = row.locator('.msg-text').first; bb = t.bounding_box(); t.dispatch_event('contextmenu', {'clientX': bb['x'] + bb['width'] / 2, 'clientY': bb['y'] + bb['height'] / 2, 'bubbles': True, 'cancelable': True})
    try: pg.wait_for_selector('[role=menu]', timeout=5000)
    except Exception: pg.screenshot(path='/tmp/ui_comfort_b.png'); print('DBG', errs[-3:], row.locator('.msg-text').count(), row.evaluate('e=>e.outerHTML.length')); raise
    return row
def conv_menu(pg): pg.click('#chat-header button[aria-label="Weitere Aktionen"], header button[aria-label="Weitere Aktionen"]'); pg.wait_for_selector('[role=menu]')

with sync_playwright() as p:
    br = p.chromium.launch(executable_path=__import__('glob').glob('/opt/pw-browsers/chromium-*/chrome-linux*/chrome')[-1], args=['--headless=new', '--no-sandbox'])
    ca = br.new_context(viewport={'width': 1400, 'height': 900}); cb = br.new_context(viewport={'width': 1400, 'height': 900})
    a = login(ca, 'anna@muster.ch', 'Sehr-sicher-2026!'); b = login(cb, 'bob@muster.ch', 'Bob-Passwort-2026!')
    open_chat(a); open_chat(b)
    t1 = f'Merkbar {RUN}'; send(a, t1); b.wait_for_selector(f'#message-list >> text={t1}', timeout=15000)

    # ---------------------------------------------------------------- Merken
    row = msg_menu(b, t1)
    chk('Menü bietet «Merken», «Erinnere mich …» und «Ab hier als ungelesen markieren»', all(b.locator('[role=menu] >> text=' + x).count() for x in ['Merken', 'Erinnere mich', 'Ab hier als ungelesen']))
    menu_item(b, 'Merken'); b.wait_for_selector('#message-list [title="Gemerkt"]', timeout=5000)
    chk('Merk-Symbol an der Nachricht', b.locator('#message-list [data-mid]', has_text=t1).locator('[title="Gemerkt"]').count() == 1)
    chk('Beim Absender kein Merk-Symbol', a.locator('#message-list [title="Gemerkt"]').count() == 0)
    row = msg_menu(b, t1); chk('Menü zeigt jetzt «Markierung entfernen»', b.locator('[role=menu] >> text=Markierung entfernen').count() == 1); b.keyboard.press('Escape')
    b.click('#saved-btn'); b.wait_for_selector('[role=dialog] >> text=Gemerkt und Erinnerungen')
    chk('Übersicht listet die gemerkte Nachricht', b.locator('[role=dialog]', has_text=t1).count() == 1)
    b.locator('[role=dialog] button', has_text=t1).first.click(); b.wait_for_timeout(600)
    chk('Klick öffnet die Unterhaltung an der Nachricht', b.locator('[role=dialog]').count() == 0 and b.locator('#message-list [data-mid]', has_text=t1).count() == 1)
    b.click('#saved-btn'); b.wait_for_selector('[role=dialog] >> text=Gemerkt und Erinnerungen'); b.locator('[role=dialog] button[aria-label="Markierung entfernen"]').first.click(); b.wait_for_timeout(600)
    chk('Entfernen in der Übersicht räumt auch die Nachricht auf', b.locator('[role=dialog] >> text=Noch nichts gemerkt').count() == 1 and b.locator('#message-list [title="Gemerkt"]').count() == 0)
    b.keyboard.press('Escape'); b.wait_for_timeout(200)

    # ------------------------------------------------------------ Erinnerungen
    msg_menu(b, t1); menu_item(b, 'Erinnere mich'); b.wait_for_selector('[role=menu] >> text=In 1 Stunde')
    chk('Zeitauswahl mit Vorgaben', all(b.locator('[role=menu] >> text=' + x).count() for x in ['In 30 Minuten', 'In 3 Stunden', 'Montag', 'Eigener Zeitpunkt']))
    menu_item(b, 'In 1 Stunde'); b.wait_for_selector('#message-list [title^="Erinnerung"]', timeout=5000)
    chk('Wecker-Symbol an der Nachricht', b.locator('#message-list [data-mid]', has_text=t1).locator('[title^="Erinnerung"]').count() == 1)
    due = sql(f"select count(*) from message_reminders r join users u on u.id=r.user_id where u.email='bob@muster.ch' and r.fired_at is null")
    chk('Erinnerung gespeichert', due == '1', due)
    msg_menu(b, t1); chk('Menü zeigt «Erinnerung ändern»', b.locator('[role=menu] >> text=Erinnerung ändern').count() == 1)
    menu_item(b, 'Erinnerung ändern'); b.wait_for_selector('[role=menu] >> text=Eigener Zeitpunkt')
    chk('Zeitauswahl bietet «Erinnerung entfernen»', b.locator('[role=menu] >> text=Erinnerung entfernen').count() == 1)
    menu_item(b, 'Eigener Zeitpunkt'); b.wait_for_selector('[role=dialog] input[type=datetime-local]')
    b.fill('[role=dialog] input[type=datetime-local]', '2020-01-01T10:00'); b.click('[role=dialog] button:has-text("Erinnern")')
    chk('Zeitpunkt in der Vergangenheit wird abgewiesen', b.locator('[role=dialog] [role=alert]').is_visible())
    b.keyboard.press('Escape'); b.wait_for_timeout(200)
    b.click('#saved-btn'); b.wait_for_selector('[role=dialog] >> text=Gemerkt und Erinnerungen'); b.click('[role=dialog] [role=tab]:has-text("Erinnerungen")'); b.wait_for_timeout(600)
    chk('Reiter «Erinnerungen» listet sie', b.locator('[role=dialog]', has_text=t1).count() == 1 and b.locator('[role=dialog] >> text=Erinnerung:').count() >= 1)
    b.keyboard.press('Escape'); b.wait_for_timeout(200)
    n0 = int(sql("select count(*) from notifications n join users u on u.id=n.user_id where u.email='bob@muster.ch' and n.read_at is null"))
    sql("update message_reminders r join users u on u.id=r.user_id set r.remind_at = date_sub(utc_timestamp(), interval 1 minute) where u.email='bob@muster.ch' and r.fired_at is null")
    end = time.time() + 20
    while time.time() < end and int(sql("select count(*) from notifications n join users u on u.id=n.user_id where u.email='bob@muster.ch' and n.type='reminder'")) == 0: b.wait_for_timeout(500)
    badge = ''
    end = time.time() + 20
    while time.time() < end and 'ungelesen' not in (badge or ''):
        b.wait_for_timeout(700); badge = b.locator('button[aria-label^="Benachrichtigungen"]').first.get_attribute('aria-label')
    chk('Fällige Erinnerung erscheint ohne Neuladen im Glockenzähler', 'ungelesen' in (badge or ''), badge)
    b.click('button[aria-label^="Benachrichtigungen"]'); b.wait_for_timeout(800)
    chk('Benachrichtigung «Erinnerung: …» mit Wecker-Symbol', b.locator('text=Erinnerung: Anna Admin').count() >= 1 and b.locator('i.bx-alarm').count() >= 1)
    b.keyboard.press('Escape'); b.mouse.click(700, 450); b.wait_for_timeout(300)

    # ------------------------------------------------------- Stummschalten mit Dauer
    conv_menu(b); chk('Menü: «Stummschalten …»', b.locator('[role=menu] >> text=Stummschalten').count() == 1); menu_item(b, 'Stummschalten'); b.wait_for_selector('[role=menu] >> text=Für 1 Stunde')
    chk('Dauer wählbar', all(b.locator('[role=menu] >> text=' + x).count() for x in ['Für 8 Stunden', 'Für 1 Woche', 'Unbefristet']) and b.locator('[role=menu] >> text=/^Bis /').count() == 1)
    menu_item(b, 'Für 1 Stunde'); b.wait_for_timeout(700)
    chk('Kopfzeile zeigt stumm mit Zeitangabe', b.locator('header [title^="Stummgeschaltet bis"], #chat-header [title^="Stummgeschaltet bis"]').count() >= 1 or b.locator('[title^="Stummgeschaltet bis"]').count() >= 1)
    chk('Liste zeigt stumm mit Zeitangabe', b.locator(f'#sidebar [data-cid="{DIRECT}"] [title^="Stumm bis"]').count() == 1)
    conv_menu(b); chk('Menü bietet jetzt «Stummschaltung aufheben (bis …)»', b.locator('[role=menu] >> text=/Stummschaltung aufheben \\(bis/').count() == 1)
    # Ablauf: Server und Gerät heben die Stummschaltung zeitgerecht auf
    b.keyboard.press('Escape')
    sql("update conversation_members m join users u on u.id=m.user_id set m.muted_until = date_sub(utc_timestamp(), interval 1 minute) where u.email='bob@muster.ch' and m.conversation_id=" + DIRECT)
    b.reload(); b.wait_for_selector('#sidebar'); b.wait_for_timeout(800)
    chk('Nach Ablauf nicht mehr stumm', b.locator(f'#sidebar [data-cid="{DIRECT}"] i.bx-bell-off').count() == 0)
    open_chat(b); conv_menu(b); menu_item(b, 'Stummschalten'); b.wait_for_selector('[role=menu] >> text=Unbefristet'); menu_item(b, 'Unbefristet'); b.wait_for_timeout(600)
    chk('Unbefristet: stumm ohne Zeitangabe', b.locator(f'#sidebar [data-cid="{DIRECT}"] i.bx-bell-off').count() == 1 and b.locator('[title^="Stumm bis"]').count() == 0)
    conv_menu(b); menu_item(b, 'Stummschaltung aufheben'); b.wait_for_timeout(500)
    chk('Aufgehoben', b.locator(f'#sidebar [data-cid="{DIRECT}"] i.bx-bell-off').count() == 0)

    # ----------------------------------------------------------- Ungelesen-Marke
    t2 = f'Zweite {RUN}'; send(a, t2); b.wait_for_selector(f'#message-list >> text={t2}', timeout=15000); b.wait_for_timeout(1200)
    chk('Ausgangslage: gelesen', b.locator(f'#sidebar [data-cid="{DIRECT}"] [aria-label$="ungelesen"]').count() == 0)
    conv_menu(b); chk('Menü bietet «Als ungelesen markieren»', b.locator('[role=menu] >> text=Als ungelesen markieren').count() == 1); menu_item(b, 'Als ungelesen markieren'); b.wait_for_timeout(800)
    chk('Unterhaltung wird verlassen und zeigt Ungelesen-Zähler', b.locator('#composer-input').is_hidden() and b.locator(f'#sidebar [data-cid="{DIRECT}"] [aria-label$="ungelesen"]').count() == 1)
    open_chat(b); b.wait_for_timeout(500)
    chk('Beim erneuten Öffnen die «Ungelesene Nachrichten»-Linie vor der Nachricht', b.locator('#unread-separator').count() == 1)
    own_text = f'Eigene {RUN}'; send(b, own_text)
    b.wait_for_timeout(1500)
    msg_menu(b, own_text); chk('Eigene Nachricht: kein «Ab hier als ungelesen markieren»', b.locator('[role=menu] >> text=Ab hier als ungelesen').count() == 0); b.keyboard.press('Escape')
    msg_menu(b, t1); menu_item(b, 'Ab hier als ungelesen'); b.wait_for_timeout(800)
    chk('Ab einer Nachricht: Zähler zeigt mindestens zwei', b.locator(f'#sidebar [data-cid="{DIRECT}"] [aria-label$="ungelesen"]').count() == 1 and int(b.locator(f'#sidebar [data-cid="{DIRECT}"] [aria-label$="ungelesen"]').first.inner_text()) >= 2)
    open_chat(b)

    # ---------------------------------------------------------- Status mit Ablauf
    b.click('button[aria-label="Einstellungen"]'); b.wait_for_selector('[role=dialog] >> text=Statusnachricht')
    chk('Schnellauswahl und Löschzeit vorhanden', b.locator('[role=dialog] button:has-text("In Besprechung")').count() == 1 and b.locator('select[aria-label="Statusmeldung automatisch löschen"]').count() == 1)
    b.click('[role=dialog] button:has-text("In Besprechung")')
    chk('Schnellauswahl füllt Text und Dauer (1 Stunde)', b.input_value('[role=dialog] input[maxlength="140"]') == 'In Besprechung' and b.input_value('select[aria-label="Statusmeldung automatisch löschen"]') == '1h')
    b.click('[role=dialog] button:has-text("Speichern")'); b.wait_for_timeout(900)
    row = sql("select status_message, status_until is not null from users where email='bob@muster.ch'").split('\t')
    chk('Gespeichert mit Ablaufzeit', row == ['In Besprechung', '1'], row)
    chk('Seitenleiste zeigt den Status', b.locator('#sidebar >> text=In Besprechung').count() >= 1)
    a.reload(); a.wait_for_selector('#sidebar'); open_chat(a); a.wait_for_timeout(500)
    chk('Gegenüber sieht den Status in der Kopfzeile', a.locator('header >> text=In Besprechung').count() >= 1 or a.locator('text=In Besprechung').count() >= 1)
    sql("update users set status_until = date_sub(utc_timestamp(), interval 1 minute) where email='bob@muster.ch'")
    a.reload(); a.wait_for_selector('#sidebar'); open_chat(a); a.wait_for_timeout(500)
    chk('Nach Ablauf verschwindet der Status beim Gegenüber', a.locator('text=In Besprechung').count() == 0)
    b.keyboard.press('Escape'); b.reload(); b.wait_for_selector('#sidebar'); b.wait_for_timeout(500)
    chk('…und bei sich selbst', b.locator('#sidebar >> text=In Besprechung').count() == 0)
    chk('Keine JavaScript-Fehler', not errs, errs)
    if not ok: b.screenshot(path='/tmp/ui_comfort_b.png'); a.screenshot(path='/tmp/ui_comfort_a.png')
    br.close()
print('ALLES OK' if ok else 'FEHLER'); sys.exit(0 if ok else 1)
