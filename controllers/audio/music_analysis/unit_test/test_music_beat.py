# SPDX-FileCopyrightText: 2026 OpenRoadCode contributors
# SPDX-License-Identifier: MIT
"""Onset response must decay on sustained music and retrigger on a new hit."""

from itertools import pairwise

import numpy as np

from controllers.audio.music_analysis.music_analyzer import MusicAnalyzer
from controllers.audio.music_analysis.music_visualizer_session import MusicVisualizerSession


def test_beat_attacks_decays_and_retriggers_without_silence_pulses() -> None:
    analyzer = MusicAnalyzer()
    quiet = np.zeros(2048)
    tone = 0.5 * np.sin(np.arange(2048) * 2 * np.pi * 70 / 48000)
    assert analyzer.analyze(quiet.tolist(), 48000).beat == 0
    attack = analyzer.analyze(tone.tolist(), 48000)
    assert attack.beat > 0.8
    sustained = [analyzer.analyze(tone.tolist(), 48000).beat for _ in range(12)]
    assert all(a > b for a, b in pairwise([attack.beat] + sustained))
    assert sustained[-1] < 0.05
    for _ in range(5):
        analyzer.analyze(quiet.tolist(), 48000)
    assert analyzer.analyze(tone.tolist(), 48000).beat > 0.8
    analyzer.clear_zeroize()
    assert analyzer.analyze(quiet.tolist(), 48000).beat == 0


def test_native_presentation_preserves_onsets_and_percussion() -> None:
    analyzer = MusicAnalyzer()
    analyzer.analyze(np.zeros(2048).tolist(), 48000)
    tone = 0.5 * np.sin(np.arange(2048) * 2 * np.pi * 70 / 48000)
    state = analyzer.analyze(tone.tolist(), 48000)
    frame = MusicVisualizerSession.to_visualizer_frame(state)
    assert frame.beat == state.beat
    assert frame.kick == state.percussion.kick
    assert frame.snare == state.percussion.snare
    assert frame.cymbal == state.percussion.cymbal
