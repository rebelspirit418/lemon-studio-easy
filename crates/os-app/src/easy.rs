// Copyright (C) 2026 ItsAlphaNeon
// SPDX-License-Identifier: GPL-3.0-or-later
// This file is part of Lemon Studio: https://github.com/ItsAlphaNeon/Lemon-Studio

//! Easy mode: "parts, one under another". While a pattern is open in the piano roll, the notes of the other patterns
//! that play at the same time in the arranger (drums on the track above, bass below...) are drawn under its own
//! notes as coloured song ghosts, so a part can be written against the others without remembering them.

use os_model::{Clip, ClipSource, Note, Rgb};

use crate::app::State;

/// A note of another pattern, moved into the open pattern's time, with that pattern's colour.
pub struct SongGhost {
    pub note: Note,
    pub color: Option<Rgb>,
}

/// The clip's start inside its pattern and how much of the pattern it plays, in ticks (as the engine plays it).
fn window(s: &State, c: &Clip, pattern: u16) -> (i64, i64) {
    match c.window {
        Some(w) => (w.0.max(0.0).round() as i64, i64::from(c.length)),
        None => (0, i64::from(s.session.project.pattern_length(pattern))),
    }
}

/// The song ghosts for the pattern open in the piano roll (empty while Ghost channels is off, Alt+V, or the pattern
/// is not in the arranger). They are taken at the clip last opened from the arranger, else at the pattern's first
/// clip.
pub fn song_ghosts(s: &State) -> Vec<SongGhost> {
    let mut out = Vec::new();
    if !s.piano.ghosts {
        return out;
    }
    let cur = s.pattern();
    let clips = crate::playlist::clips(&s.session);
    let mine = |c: &&Clip| c.source == ClipSource::Pattern(cur);
    let anchor = s.playlist.edited_clip.and_then(|i| clips.get(i)).filter(mine).or_else(|| clips.iter().filter(mine).min_by_key(|c| c.position));
    let Some(a) = anchor else { return out };
    let (a_from, a_len) = window(s, a, cur);
    let a_start = i64::from(a.position);
    let a_end = a_start + a_len;
    // Song tick of the open pattern's tick 0.
    let a_origin = a_start - a_from;
    for c in clips.iter().filter(|c| !c.muted) {
        let ClipSource::Pattern(q) = c.source else { continue };
        if q == cur || !crate::playlist::track_on(&s.session, c.track) {
            continue;
        }
        let (from, len) = window(s, c, q);
        let start = i64::from(c.position);
        if start >= a_end || start + len <= a_start {
            continue;
        }
        let Some(p) = s.session.project.pattern(q) else { continue };
        let origin = start - from;
        for n in p.notes.iter().filter(|n| !n.muted()) {
            let pos = i64::from(n.position);
            if pos < from || pos >= from + len {
                continue;
            }
            let song = origin + pos;
            if song < a_start || song >= a_end {
                continue;
            }
            let mut note = *n;
            note.position = (song - a_origin).max(0) as u32;
            out.push(SongGhost { note, color: p.color });
        }
    }
    out
}

// ---------------------------------------------------------------------------------------------------------------
// Audacity-style editing in the arranger: a left drag selects time on some tracks (`PlaylistState::range` and
// `ed_tracks`); these commands cut, copy, paste, delete, split, silence and repeat that piece. Each is one undo step.

use crate::playlist::{self as pl, PItem};

/// The editing commands (keys as in Audacity).
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Edit {
    /// Ctrl+X: copy, then delete and close the gap.
    Cut,
    /// Ctrl+C.
    Copy,
    /// Ctrl+V: insert at the cursor on the current track (what is after moves right).
    Paste,
    /// Delete: remove the piece and close the gap.
    Delete,
    /// Ctrl+L / Ctrl+K: remove the piece, leave the gap.
    Silence,
    /// Ctrl+I: cut the clips at the selection's edges (or at the cursor).
    Split,
    /// Ctrl+D: repeat the piece right after itself.
    Duplicate,
    /// Ctrl+A in a track: the whole track(s).
    SelectTrack,
    /// Ctrl+R: the selected piece (or the selected clips) plays backwards. Audio clips only.
    Reverse,
    /// Ctrl+Z / Ctrl+Y, in the menu.
    Undo,
    Redo,
}

/// The selected piece: (start, end, first track, last track), when it has a length.
pub fn region(s: &State) -> Option<(u32, u32, u16, u16)> {
    let (a, b) = s.playlist.range.filter(|r| r.1 > r.0)?;
    let (t0, t1) = s.playlist.ed_tracks?;
    Some((a, b, t0, t1))
}

/// The tracks commands without a piece act on: the selection's, else the current one.
fn tracks(s: &State) -> (u16, u16) {
    s.playlist.ed_tracks.unwrap_or((s.playlist.track, s.playlist.track))
}

/// The part of clip `c` that lies in `a..b`, as a clip of its own.
fn trimmed(s: &State, c: &Clip, a: u32, b: u32) -> Option<Clip> {
    let (lo, hi) = (c.position.max(a), c.end().min(b));
    if hi <= lo {
        return None;
    }
    let (w0, _) = pl::window(&s.session, c);
    let off = pl::to_src(&s.session, c.source, f64::from(lo - c.position));
    let len = pl::to_src(&s.session, c.source, f64::from(hi - lo));
    let mut n = *c;
    n.position = lo;
    n.length = hi - lo;
    n.window = Some((w0 + off, w0 + off + len));
    n.set_id(0);
    Some(n)
}

fn on(c: &Clip, t0: u16, t1: u16) -> bool {
    c.track >= t0 && c.track <= t1
}

/// Removes what lies in `a..b` on tracks `t0..=t1`; with `close` the later clips there move left by its length.
fn remove_piece(s: &mut State, a: u32, b: u32, t0: u16, t1: u16, close: bool) {
    pl::slice(&mut s.session, a, t0, t1);
    pl::slice(&mut s.session, b, t0, t1);
    let inside: Vec<usize> = pl::clips(&s.session).iter().enumerate().filter(|(_, c)| on(c, t0, t1) && c.position >= a && c.end() <= b).map(|(i, _)| i).collect();
    pl::remove(s, inside);
    if close {
        let len = b - a;
        for c in &mut pl::arr_mut(&mut s.session).clips {
            if on(c, t0, t1) && c.position >= b {
                c.position -= len;
            }
        }
    }
    s.session.dirty = true;
}

/// Opens a gap of `len` at `at` on tracks `t0..=t1` (clips there are cut at `at`, the later ones move right).
fn open_gap(s: &mut State, at: u32, len: u32, t0: u16, t1: u16) {
    pl::slice(&mut s.session, at, t0, t1);
    for c in &mut pl::arr_mut(&mut s.session).clips {
        if on(c, t0, t1) && c.position >= at {
            c.position += len;
        }
    }
}

fn copy_piece(s: &mut State, a: u32, b: u32, t0: u16, t1: u16) -> usize {
    let mut out: Vec<Clip> = pl::clips(&s.session).iter().filter(|c| on(c, t0, t1)).filter_map(|c| trimmed(s, c, a, b)).collect();
    // Kept relative to the piece: its start at 0, its first track at 0.
    for c in &mut out {
        c.position -= a;
        c.track -= t0;
    }
    s.playlist.ed_clip = out;
    s.playlist.ed_clip_len = b - a;
    s.playlist.ed_clip.len()
}

/// Puts the copied piece at `at` on tracks from `t`, after opening a gap for it.
fn paste_piece(s: &mut State, at: u32, t: u16) -> bool {
    if s.playlist.ed_clip.is_empty() {
        return false;
    }
    let len = s.playlist.ed_clip_len;
    let rows = s.playlist.ed_clip.iter().map(|c| c.track).max().unwrap_or(0);
    let last = (t + rows).min(pl::TRACKS - 1);
    open_gap(s, at, len, t, last);
    let first = pl::clips(&s.session).len();
    let new: Vec<Clip> = s.playlist.ed_clip.iter().map(|c| {
        let mut n = *c;
        n.position += at;
        n.track = (n.track + t).min(pl::TRACKS - 1);
        n
    }).collect();
    pl::arr_mut(&mut s.session).clips.extend(new);
    let n = pl::clips(&s.session).len();
    s.playlist.range = Some((at, at + len));
    s.playlist.ed_tracks = Some((t, last));
    s.playlist.sel = (first..n).collect();
    s.session.dirty = true;
    true
}

/// Runs an editing command; returns the hint bar's message.
pub fn run(s: &mut State, e: Edit) -> Option<String> {
    let need = "Select a piece first: drag in a track";
    match e {
        Edit::Copy => {
            let (a, b, t0, t1) = region(s)?;
            let n = copy_piece(s, a, b, t0, t1);
            Some(format!("Copied ({n} clip parts)"))
        }
        Edit::Cut => {
            let Some((a, b, t0, t1)) = region(s) else { return Some(need.into()) };
            copy_piece(s, a, b, t0, t1);
            pl::arr_edit(s, "Cut", |s| remove_piece(s, a, b, t0, t1, true));
            s.playlist.range = None;
            Some("Cut".into())
        }
        Edit::Delete => {
            let Some((a, b, t0, t1)) = region(s) else { return Some(need.into()) };
            pl::arr_edit(s, "Delete", |s| remove_piece(s, a, b, t0, t1, true));
            s.playlist.range = None;
            Some("Deleted".into())
        }
        Edit::Silence => {
            let Some((a, b, t0, t1)) = region(s) else { return Some(need.into()) };
            pl::arr_edit(s, "Silence", |s| remove_piece(s, a, b, t0, t1, false));
            Some("Silenced".into())
        }
        Edit::Paste => {
            if s.playlist.ed_clip.is_empty() {
                return Some("Nothing copied yet".into());
            }
            let (at, t) = match region(s) {
                Some((a, _, t0, _)) => (a, t0),
                None => (s.session.song_pos, tracks(s).0),
            };
            if let Some((a, b, t0, t1)) = region(s) {
                // Pasting over a selection replaces it, as in Audacity.
                pl::arr_edit(s, "Paste", |s| {
                    remove_piece(s, a, b, t0, t1, true);
                    paste_piece(s, at, t)
                });
            } else {
                pl::arr_edit(s, "Paste", |s| paste_piece(s, at, t));
            }
            Some("Pasted".into())
        }
        Edit::Split => {
            let (t0, t1) = tracks(s);
            let cuts: Vec<u32> = match region(s) {
                Some((a, b, ..)) => vec![a, b],
                None => vec![s.session.song_pos],
            };
            let n = pl::arr_edit(s, "Split", |s| cuts.iter().map(|&t| pl::slice(&mut s.session, t, t0, t1)).sum::<usize>());
            Some(if n == 0 { "Nothing to split here".into() } else { "Split".into() })
        }
        Edit::Duplicate => {
            let Some((a, b, t0, t1)) = region(s) else { return Some(need.into()) };
            let keep = (std::mem::take(&mut s.playlist.ed_clip), s.playlist.ed_clip_len);
            copy_piece(s, a, b, t0, t1);
            pl::arr_edit(s, "Duplicate", |s| paste_piece(s, b, t0));
            (s.playlist.ed_clip, s.playlist.ed_clip_len) = keep;
            Some("Duplicated".into())
        }
        Edit::Undo => crate::history_ui::undo(s),
        Edit::Redo => crate::history_ui::redo(s),
        Edit::Reverse => {
            let n = pl::arr_edit(s, "Reverse", reverse);
            Some(if n == 0 { "Reverse: select a piece of an audio clip first".into() } else { format!("Reversed ({n})") })
        }
        Edit::SelectTrack => {
            let (t0, t1) = tracks(s);
            let end = pl::clips(&s.session).iter().filter(|c| on(c, t0, t1)).map(Clip::end).max()?;
            let start = pl::clips(&s.session).iter().filter(|c| on(c, t0, t1)).map(|c| c.position).min()?;
            s.playlist.range = Some((start, end));
            s.playlist.ed_tracks = Some((t0, t1));
            None
        }
    }
}

/// The right-click menu's editing part (Audacity's), greyed where it has nothing to act on.
pub fn menu_items(s: &State) -> Vec<PItem> {
    let has = region(s).is_some();
    let it = |label: &'static str, key: &'static str, e: Edit, on: bool| {
        let i = PItem::new(label, pl::Cmd::Easy(e)).key(key);
        if on { i } else { i.off() }
    };
    vec![
        it("Отменить", "Ctrl+Z", Edit::Undo, true),
        it("Повторить", "Ctrl+Y", Edit::Redo, true),
        PItem::sep(),
        it("Вырезать", "Ctrl+X", Edit::Cut, has),
        it("Копировать", "Ctrl+C", Edit::Copy, has),
        it("Вставить", "Ctrl+V", Edit::Paste, !s.playlist.ed_clip.is_empty()),
        it("Удалить", "Delete", Edit::Delete, has),
        it("Тишина (оставить пустое место)", "Ctrl+L", Edit::Silence, has),
        PItem::sep(),
        it("Разделить здесь (Split here)", "Ctrl+I", Edit::Split, true),
        it("Дублировать кусок", "Ctrl+D", Edit::Duplicate, has),
        it("Реверс (задом наперёд)", "Ctrl+R", Edit::Reverse, has || !s.playlist.sel.is_empty()),
        it("Выделить всю дорожку", "Ctrl+A", Edit::SelectTrack, true),
    ]
}

/// Keys of the editing commands while a piece or a track is selected (Audacity's). `None`: the key is not one.
pub fn key_edit(s: &State, key: &crate::keys::Key, ctrl: bool, alt: bool, shift: bool) -> Option<Edit> {
    use crate::keys::{Key, NamedKey};
    if alt || shift || s.playlist.ed_tracks.is_none() {
        return None;
    }
    let has = region(s).is_some();
    match key {
        Key::Named(NamedKey::Delete) if !ctrl && has => Some(Edit::Delete),
        Key::Character(c) if ctrl => match c.to_ascii_lowercase().as_str() {
            "x" if has => Some(Edit::Cut),
            "c" if has => Some(Edit::Copy),
            "v" if !s.playlist.ed_clip.is_empty() => Some(Edit::Paste),
            "l" | "k" if has => Some(Edit::Silence),
            "i" => Some(Edit::Split),
            "d" if has => Some(Edit::Duplicate),
            "a" => Some(Edit::SelectTrack),
            "r" if has => Some(Edit::Reverse),
            _ => None,
        },
        _ => None,
    }
}

/// Ctrl+R: the audio clips of the selected piece (cut at its edges), else the selected clips, play backwards: each
/// takes a reversed copy of its sample channel (one per channel) and the mirrored part of the sample. Returns how many.
fn reverse(s: &mut State) -> usize {
    let idx: Vec<usize> = match region(s) {
        Some((a, b, t0, t1)) => {
            pl::slice(&mut s.session, a, t0, t1);
            pl::slice(&mut s.session, b, t0, t1);
            pl::clips(&s.session).iter().enumerate().filter(|(_, c)| on(c, t0, t1) && c.position >= a && c.end() <= b).map(|(i, _)| i).collect()
        }
        None => s.playlist.sel.clone(),
    };
    let mut twins: Vec<(u16, u16)> = Vec::new();
    let mut n = 0;
    for i in idx {
        let Some(c) = pl::clips(&s.session).get(i).copied() else { continue };
        let ClipSource::Channel(ch) = c.source else { continue };
        if pl::source_kind(&s.session, c.source) != pl::PickKind::Audio {
            continue;
        }
        let twin = match twins.iter().find(|t| t.0 == ch) {
            Some(t) => t.1,
            None => {
                let Some(row) = s.session.project.channels.iter().position(|x| x.index == ch) else { continue };
                let at = crate::edit::rack::clone_channel_reversed(&mut s.session, row);
                let new = s.session.project.channels[at].index;
                twins.push((ch, new));
                new
            }
        };
        let total = pl::to_src(&s.session, c.source, f64::from(pl::source_len(&s.session, c.source)));
        let (w0, w1) = pl::window(&s.session, &c);
        let clip = &mut pl::arr_mut(&mut s.session).clips[i];
        clip.source = ClipSource::Channel(twin);
        clip.window = Some(((total - w1).max(0.0), (total - w0).max(0.0)));
        n += 1;
    }
    s.session.dirty |= n > 0;
    n
}

/// The arranger's zoom (Audacity's buttons): `1` in, `-1` out (around the playhead when it is in view, else the
/// middle), `0` the whole song, `2` the selection.
pub fn zoom(s: &mut State, grid: os_ui::Rect, how: i8) {
    let bar_ticks = f64::from(pl::bar(&s.session).max(1));
    let (bar_w, scroll) = (s.playlist_bar_w, s.playlist_scroll.0);
    let fit = |s: &mut State, a: u32, b: u32| {
        let bars = (f64::from(b.saturating_sub(a)) / bar_ticks).max(0.25) as f32;
        s.playlist_bar_w = (grid.w * 0.95 / bars).clamp(4.0, 600.0);
        s.playlist_scroll.0 = (f64::from(a) / bar_ticks) as f32 * s.playlist_bar_w;
    };
    match how {
        0 => {
            let end = pl::clips(&s.session).iter().map(Clip::end).max().unwrap_or(0).max(pl::bar(&s.session) * 4);
            fit(s, 0, end);
        }
        2 => {
            if let Some((a, b)) = s.playlist.range.filter(|r| r.1 > r.0) {
                fit(s, a, b);
            }
        }
        _ => {
            let head = (f64::from(s.session.song_pos) / bar_ticks) as f32 * bar_w - scroll;
            let at = if (0.0..=grid.w).contains(&head) { head } else { grid.w / 2.0 };
            let bar = (scroll + at) / bar_w;
            s.playlist_bar_w = (bar_w * if how > 0 { 2.0 } else { 0.5 }).clamp(4.0, 600.0);
            s.playlist_scroll.0 = (bar * s.playlist_bar_w - at).max(0.0);
        }
    }
}
