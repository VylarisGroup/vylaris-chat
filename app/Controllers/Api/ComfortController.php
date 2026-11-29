<?php
declare(strict_types=1);

namespace App\Controllers\Api;

use App\Core\Controller;
use App\Core\Request;
use App\Core\Response;
use App\Services\Bookmarks;
use App\Services\Reminders;

/** Persönliche Merkhilfen: Merkliste und Erinnerungen an Nachrichten. */
final class ComfortController extends Controller
{
    private function id(Request $r): int
    {
        return (int) ($r->params['id'] ?? 0);
    }

    public function bookmarks(Request $r): Response
    {
        return $this->json(['bookmarks' => Bookmarks::listFor((int) $this->user()['id'])]);
    }

    public function bookmark(Request $r): Response
    {
        Bookmarks::set((int) $this->user()['id'], $this->id($r), true);
        return $this->json(['bookmarked' => true], 201);
    }

    public function unbookmark(Request $r): Response
    {
        Bookmarks::set((int) $this->user()['id'], $this->id($r), false);
        return $this->json(['bookmarked' => false]);
    }

    public function reminders(Request $r): Response
    {
        return $this->json(['reminders' => Reminders::listFor((int) $this->user()['id'])]);
    }

    public function remind(Request $r): Response
    {
        $res = Reminders::set((int) $this->user()['id'], $this->id($r), $r->str('remind_at', '', 40));
        return $this->json(['reminder' => $res], 201);
    }

    public function unremind(Request $r): Response
    {
        Reminders::cancel((int) $this->user()['id'], $this->id($r));
        return $this->json(['ok' => true]);
    }
}
