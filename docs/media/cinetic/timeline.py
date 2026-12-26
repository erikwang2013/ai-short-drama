# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Shared clock for the Cinetic launch film (picture + sound).

30 fps, 21.5 s. Every event is expressed in absolute frames so the renderer
and the synthesizer cannot drift apart.
"""

FPS = 30
DURATION = 21.5
FRAMES = int(round(DURATION * FPS))  # 645

# Shot boundaries: [start, end) in frames.
S1, S2, S3, S4, S5, S6, S7 = range(7)
SHOTS = [
    (0, 90),      # S1  剧本 -> 结构化分镜   (0.0 - 3.0 s)
    (90, 180),    # S2  资产绑定             (3.0 - 6.0 s)
    (180, 300),   # S3  关键帧/视频/配音     (6.0 - 10.0 s)
    (300, 390),   # S4  审片                 (10.0 - 13.0 s)
    (390, 465),   # S5  FFmpeg 合成导出      (13.0 - 15.5 s)
    (465, 555),   # S6  一套内核·三种皮肤    (15.5 - 18.5 s)
    (555, 645),   # S7  定版                 (18.5 - 21.5 s)
]

# End card: everything settled by HOLD_START, then completely still.
END_HOLD_START = 600  # 20.0 s -> 1.5 s stationary hold

# Key beat frames (also used as sound cues).
CUE = {
    # S1
    "scan": 15, "row0": 22, "row1": 26, "row2": 30, "row3": 34,
    "struct_ok": 52, "s1_morph": 74,
    # S2
    "dock_scene": 104, "dock_char": 118, "dock_coat": 132, "dock_prop": 146,
    "bound_all": 154, "pet_run_in": 160, "rail_zip1": 172,
    # S3
    "decode": 182, "gen_kf_done": 204, "gw_request": 204, "gw_timeout": 214,
    "gw_fallback": 220, "gw_ok": 230, "gen_video_done": 230, "gen_voice_done": 256,
    "gen_sub_done": 272,
    # S4
    "review_in": 300, "chk0": 314, "chk1": 320, "chk2": 326, "chk3": 332, "chk4": 338,
    "press": 345, "glide": 362,
    # S5
    "render0": 400, "render1": 408, "render2": 420, "render3": 430, "render4": 440,
    "absorb": 450,
    # S6
    "kernel_in": 465, "split": 494, "headline_roll": 492, "roll_in": 497,
    "skins_in": 504, "base_strip": 514, "pet_pop": 518, "pet_jump": 546,
    # S7
    "end_in": 555, "title_in": 558, "underline": 568, "links_in": 572, "end_done": 588,
}
