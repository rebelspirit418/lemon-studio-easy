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
