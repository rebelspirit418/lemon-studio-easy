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
            let n = match region(s) {
                Some((a, b, t0, t1)) => {
                    let n = copy_piece(s, a, b, t0, t1);
                    s.playlist.ed_origin = Some((a, t0, t1 - t0 + 1));
                    n
                }
                None => {
                    let n = copy_clips(s);
                    let idx = pl::with_groups(&s.session, s.playlist.sel.clone());
                    let cl: Vec<Clip> = idx.iter().filter_map(|&i| pl::clips(&s.session).get(i).copied()).collect();
                    let a = cl.iter().map(|c| c.position).min().unwrap_or(0);
                    let t0 = cl.iter().map(|c| c.track).min().unwrap_or(0);
                    let t1 = cl.iter().map(|c| c.track).max().unwrap_or(t0);
                    s.playlist.ed_origin = Some((a, t0, t1 - t0 + 1));
                    n
                }
            };
            s.playlist.ed_cursor = (s.session.song_pos, s.playlist.track);
            s.playlist.ed_pasted = 0;
            Some(format!("Скопировано ({n}). Ctrl+V: вставить под ним"))
        }
        Edit::Cut => {
            if region(s).is_none() && !s.playlist.sel.is_empty() {
                copy_clips(s);
                s.playlist.ed_origin = None;
                let idx = {
                    let mut v = pl::with_groups(&s.session, s.playlist.sel.clone());
                    v.sort_unstable();
                    v.dedup();
                    v
                };
                pl::arr_edit(s, "Cut", |s| pl::remove(s, idx));
                return Some("Вырезано".into());
            }
            let Some((a, b, t0, t1)) = region(s) else { return Some(need.into()) };
            copy_piece(s, a, b, t0, t1);
            s.playlist.ed_origin = None;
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
            pl::arr_edit(s, "Paste", paste_over);
            Some("Вставлено".into())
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
        it("Вырезать", "Ctrl+X", Edit::Cut, has || !s.playlist.sel.is_empty()),
        it("Копировать", "Ctrl+C", Edit::Copy, has || !s.playlist.sel.is_empty()),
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
    let clips_picked = !s.playlist.sel.is_empty();
    match key {
        Key::Named(NamedKey::Delete) if !ctrl && has => Some(Edit::Delete),
        Key::Character(c) if ctrl => match c.to_ascii_lowercase().as_str() {
            "x" if has || clips_picked => Some(Edit::Cut),
            "c" if has || clips_picked => Some(Edit::Copy),
            "z" => Some(Edit::Undo),
            "y" => Some(Edit::Redo),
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

/// The clips of the piece `a..b` on tracks `t0..=t1`, cut out at its edges.
pub fn piece_clips(s: &mut State, a: u32, b: u32, t0: u16, t1: u16) -> Vec<usize> {
    pl::slice(&mut s.session, a, t0, t1);
    pl::slice(&mut s.session, b, t0, t1);
    pl::clips(&s.session).iter().enumerate().filter(|(_, c)| on(c, t0, t1) && c.position >= a && c.end() <= b).map(|(i, _)| i).collect()
}

/// Ctrl+C on clicked clips (no piece): they are the copy, kept from their earliest start and top track.
fn copy_clips(s: &mut State) -> usize {
    let idx = pl::with_groups(&s.session, s.playlist.sel.clone());
    let picked: Vec<Clip> = idx.iter().filter_map(|&i| pl::clips(&s.session).get(i).copied()).collect();
    let (Some(a), Some(t0)) = (picked.iter().map(|c| c.position).min(), picked.iter().map(|c| c.track).min()) else { return 0 };
    let end = picked.iter().map(Clip::end).max().unwrap_or(a);
    s.playlist.ed_clip = picked.into_iter().map(|mut c| {
        c.position -= a;
        c.track -= t0;
        c.set_id(0);
        c
    }).collect();
    s.playlist.ed_clip_len = end - a;
    s.playlist.ed_clip.len()
}

/// Where Ctrl+V puts the copy: under the original (one more track down each time) while the cursor is where it was
/// at the copy, else at the cursor on its track. The copy goes over what is there; nothing moves.
fn paste_over(s: &mut State) -> bool {
    if s.playlist.ed_clip.is_empty() {
        return false;
    }
    let rows = s.playlist.ed_clip.iter().map(|c| c.track).max().unwrap_or(0);
    let here = (s.session.song_pos, s.playlist.track);
    let (at, t) = match s.playlist.ed_origin {
        Some((a, t0, n)) if here == s.playlist.ed_cursor => {
            s.playlist.ed_pasted += 1;
            (a, t0 + s.playlist.ed_pasted * n)
        }
        _ => (s.session.song_pos, s.playlist.track),
    };
    let t = t.min(pl::TRACKS - 1 - rows.min(pl::TRACKS - 1));
    let first = pl::clips(&s.session).len();
    let new: Vec<Clip> = s.playlist.ed_clip.iter().map(|c| {
        let mut n = *c;
        n.position += at;
        n.track = (n.track + t).min(pl::TRACKS - 1);
        n
    }).collect();
    pl::arr_mut(&mut s.session).clips.extend(new);
    let n = pl::clips(&s.session).len();
    s.playlist.range = None;
    s.playlist.sel = (first..n).collect();
    s.session.dirty = true;
    true
}

/// The toolbar's quick instruments: label, plugin, hint.
pub const INSTRUMENTS: [(&str, &str, &str); 4] = [
    ("+ Синтезатор", "Citrus", "Синтезатор Citrus (FM): пианино, бас, клавишные, гитарные звуки в пресетах"),
    ("+ Синт 3 осц.", "Lemon Trio", "Простой синтезатор на трёх генераторах: басы, лиды, пэды"),
    ("+ Барабаны", "Lemon Drum Sampler", "Барабаны: перетащите сэмплы бочки, малого, тарелок на пэды"),
    ("+ SoundFont", "Lemon SoundFont Player", "Живые инструменты (пианино, гитара, струнные) из файла .sf2"),
];

/// A toolbar quick instrument: the instrument as a channel, a pattern named after it, its clip on the first empty
/// track at the playhead's bar (4 bars), and that pattern and channel current. Returns the hint bar's message.
pub fn add_instrument(s: &mut State, k: u8) -> String {
    use crate::control::command::Command;
    let Some(&(label, plugin, _)) = INSTRUMENTS.get(usize::from(k)) else { return String::new() };
    let name = label.trim_start_matches("+ ").to_string();
    let add = Command::AddChannel {
        name: Some(name.clone()),
        plugin: Some(plugin.into()),
        sample: None,
        track: None,
        kind: None,
        color: None,
        target: None,
        points: Vec::new(),
        children: Vec::new(),
    };
    if let Err(e) = crate::control_ui::run(s, vec![add]) {
        return e;
    }
    let row = s.session.project.channels.len().saturating_sub(1);
    let pat = Command::AddPattern { name: Some(name.clone()), color: None, number: None };
    let pid = match crate::control_ui::run(s, vec![pat]) {
        Ok((r, _)) => r.first().and_then(|v| v["pattern"].as_u64()).unwrap_or(0) as u32,
        Err(e) => return e,
    };
    let n = s.session.project.patterns.iter().map(|p| p.number).max().unwrap_or(1);
    let bar = pl::bar(&s.session).max(1);
    let at = s.session.song_pos / bar * bar;
    let used: Vec<u16> = pl::clips(&s.session).iter().map(|c| c.track).collect();
    let track = (0..pl::TRACKS).find(|t| !used.contains(t)).unwrap_or(0);
    let clip = Command::AddClip { track: track + 1, position: at, length: Some(4 * bar), pattern: Some(pid), channel: None };
    let _ = crate::control_ui::run(s, vec![clip]);
    s.set_pattern(n);
    s.rack.select_only(row);
    s.playlist.track = track;
    s.session.dirty = true;
    format!("{name}: пишите ноты в пианоролле; кубик на дорожке {}", track + 1)
}
