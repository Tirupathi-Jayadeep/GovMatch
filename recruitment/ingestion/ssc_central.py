"""Phase XIV Central, Eastern and Madhya Pradesh region qualification spans.

Each tuple gives start, exclusive end, route (zero is shared), type and
minimum service months. Offsets refer to whitespace-normalized pinned text.
Unresolved spans retain uncertain scope or incomplete wording for staff.
"""

RULES = {
    "CR10426": [
        (0, 151, 1, "education", None),
        (152, 275, 2, "education", None),
        (276, 449, 0, "experience", 12),
    ],
    "CR10526": [
        (0, 116, 1, "education", None),
        (117, 337, 2, "education", None),
        (338, 554, 0, "experience", 12),
    ],
    "CR10626": [
        (0, 151, 1, "education", None),
        (152, 381, 2, "education", None),
        (382, 603, 0, "experience", 12),
    ],
    "CR10726": [
        (0, 128, 1, "education", None),
        (129, 265, 2, "education", None),
        (266, 416, 0, "experience", 12),
    ],
    "CR10826": [
        (0, 128, 1, "education", None),
        (129, 235, 2, "education", None),
        (236, 400, 0, "experience", 12),
    ],
    "CR10926": [
        (0, 98, 1, "education", None),
        (99, 253, 2, "education", None),
        (254, 393, 0, "experience", 12),
    ],
    "CR11026": [
        (0, 86, 1, "education", None),
        (87, 190, 2, "education", None),
        (191, 333, 0, "experience", 12),
    ],
    "CR11126": [
        (0, 159, 1, "education", None),
        (160, 393, 2, "education", None),
        (394, 535, 0, "experience", 12),
    ],
    "CR11226": [
        (0, 117, 1, "education", None),
        (118, 278, 2, "education", None),
        (279, 420, 0, "experience", 12),
    ],
    "CR11326": [
        (0, 130, 1, "education", None),
        (131, 489, 2, "education", None),
        (490, 864, 0, "experience", 12),
    ],
    "CR11426": [
        (0, 115, 1, "education", None),
        (116, 216, 2, "education", None),
        (217, 313, 0, "experience", 24),
    ],
    "CR11526": [
        (0, 128, 1, "education", None),
        (129, 235, 2, "education", None),
        (236, 352, 0, "experience", 24),
    ],
    "CR11626": [
        (0, 149, 1, "education", None),
        (150, 319, 2, "education", None),
        (320, 463, 0, "experience", 24),
    ],
    "CR11726": [
        (0, 144, 1, "education", None),
        (145, 315, 2, "education", None),
        (316, 443, 0, "experience", 24),
    ],
    "CR11826": [
        (0, 142, 1, "education", None),
        (143, 265, 2, "education", None),
        (266, 360, 0, "experience", 24),
    ],
    "CR12426": [
        (0, 103, 0, "education", None),
        (104, 209, 0, "skill", None),
    ],
    "CR12526": [
        (0, 51, 0, "education", None),
        (52, 154, 0, "experience", 24),
    ],
    "CR12626": [
        (0, 111, 1, "education", None),
        (112, 150, 2, "training", None),
    ],
    "CR12826": [
        (0, 60, 0, "education", None),
        (61, 195, 0, "experience", 24),
    ],
    "CR12926": [
        (0, 116, 0, "education", None),
        (117, 333, 0, "experience", 24),
    ],
    "CR13026": [
        (0, 129, 1, "education", None),
        (130, 265, 2, "education", None),
        (266, 321, 2, "experience", 24),
    ],
    "CR13126": [
        (0, 73, 0, "education", None),
        (74, 111, 0, "experience", 24),
    ],
    "CR13226": [
        (0, 60, 0, "education", None),
        (61, 178, 1, "training", None),
        (179, 218, 1, "experience", 48),
        (219, 439, 2, "training", None),
        (440, 476, 2, "experience", 36),
    ],
    "CR13526": [
        (0, 46, 0, "education", None),
        (47, 180, 0, "unresolved", None),
    ],
    "CR13626": [
        (0, 62, 0, "education", None),
        (63, 196, 0, "unresolved", None),
    ],
    "CR13826": [
        (0, 117, 0, "education", None),
        (118, 146, 0, "unresolved", None),
    ],
    "CR13926": [
        (0, 61, 0, "education", None),
        (62, 179, 0, "experience", 36),
    ],
    "ER10126": [
        (0, 112, 0, "education", None),
        (113, 323, 0, "experience", 24),
    ],
    "ER10626": [
        (0, 278, 0, "education", None),
    ],
    "ER10726": [
        (0, 127, 1, "education", None),
        (128, 294, 2, "unresolved", None),
        (295, 363, 3, "education", None),
    ],
    "ER10826": [
        (0, 64, 0, "education", None),
        (65, 198, 0, "unresolved", None),
    ],
    "ER11126": [
        (0, 50, 0, "education", None),
        (51, 162, 0, "experience", 60),
        (163, 348, 0, "skill", None),
        (349, 546, 0, "skill", None),
        (547, 652, 0, "condition", None),
    ],
    "ER11326": [
        (0, 28, 1, "education", None),
        (29, 139, 2, "education", None),
    ],
    "ER11426": [
        (0, 67, 0, "education", None),
        (68, 138, 0, "experience", 24),
    ],
    "ER11526": [
        (0, 91, 0, "education", None),
        (92, 185, 0, "training", None),
    ],
    "ER11626": [
        (0, 133, 0, "education", None),
        (134, 236, 0, "experience", 12),
    ],
    "ER11826": [
        (0, 86, 1, "education", None),
        (87, 218, 1, "experience", 24),
        (219, 287, 2, "education", None),
    ],
    "ER12726": [
        (0, 67, 0, "education", None),
        (68, 153, 0, "education", None),
        (154, 202, 0, "experience", 24),
    ],
    "ER12926": [
        (0, 50, 0, "education", None),
        (51, 158, 0, "experience", 24),
    ],
    "ER13026": [
        (0, 96, 0, "education", None),
        (97, 254, 0, "training", None),
    ],
    "ER13126": [
        (0, 107, 0, "education", None),
        (108, 212, 0, "skill", None),
    ],
    "ER13226": [
        (0, 112, 1, "education", None),
        (113, 156, 2, "training", None),
    ],
    "ER13326": [
        (0, 80, 0, "education", None),
        (81, 297, 0, "experience", 36),
        (298, 485, 0, "experience", 24),
    ],
    "ER13526": [
        (0, 85, 1, "education", None),
        (86, 177, 2, "education", None),
    ],
    "ER13626": [
        (0, 94, 1, "education", None),
        (95, 311, 1, "experience", 36),
        (312, 410, 2, "education", None),
        (411, 478, 2, "education", None),
    ],
    "ER13726": [
        (0, 130, 0, "education", None),
    ],
    "ER13826": [
        (0, 58, 0, "licence", None),
        (59, 160, 0, "skill", None),
        (161, 231, 0, "experience", 36),
        (232, 283, 0, "education", None),
    ],
    "ER14126": [
        (0, 84, 0, "education", None),
        (85, 152, 0, "education", None),
    ],
    "ER14326": [
        (0, 101, 0, "education", None),
        (102, 338, 0, "experience", 24),
    ],
    "ER14526": [
        (0, 49, 0, "education", None),
        (50, 196, 0, "experience", 24),
    ],
    "MP10126": [
        (0, 51, 0, "education", None),
        (52, 135, 0, "training", None),
    ],
    "MP10226": [
        (0, 46, 1, "education", None),
        (47, 98, 1, "education", None),
        (99, 156, 1, "licence", None),
        (157, 261, 2, "education", None),
    ],
    "MP10426": [
        (0, 79, 0, "education", None),
        (80, 134, 0, "experience", 60),
    ],
    "MP10526": [
        (0, 133, 1, "education", None),
        (134, 193, 1, "licence", None),
        (194, 307, 2, "education", None),
        (308, 367, 2, "licence", None),
    ],
    "MP10626": [
        (0, 38, 0, "education", None),
        (39, 134, 0, "training", None),
    ],
    "MP10726": [
        (0, 221, 1, "education", None),
        (222, 360, 1, "licence", None),
        (361, 444, 2, "education", None),
        (445, 587, 2, "licence", None),
        (588, 721, 2, "experience", 12),
    ],
    "MP10826": [
        (0, 127, 0, "education", None),
        (128, 363, 0, "education", None),
        (364, 455, 0, "licence", None),
        (456, 601, 0, "experience", 24),
    ],
    "MP10926": [
        (0, 61, 0, "education", None),
        (62, 159, 0, "training", None),
    ],
    "MP11026": [
        (0, 108, 0, "education", None),
        (109, 226, 0, "training", None),
    ],
    "MP11126": [
        (0, 67, 0, "education", None),
        (68, 189, 0, "education", None),
        (190, 224, 0, "experience", 12),
    ],
    "MP11226": [
        (0, 64, 0, "education", None),
        (65, 107, 0, "education", None),
        (108, 184, 0, "experience", 12),
    ],
    "MP11326": [
        (0, 129, 1, "education", None),
        (130, 221, 1, "experience", 24),
        (222, 370, 2, "education", None),
        (371, 466, 2, "experience", 12),
    ],
    "MP11426": [
        (0, 48, 0, "education", None),
        (49, 121, 0, "education", None),
    ],
    "MP11526": [
        (0, 142, 0, "training", None),
        (143, 221, 0, "licence", None),
    ],
    "MP11626": [
        (0, 94, 0, "education", None),
        (95, 167, 0, "education", None),
        (168, 247, 0, "experience", 12),
    ],
    "MP11726": [
        (0, 101, 0, "education", None),
        (102, 186, 0, "education", None),
        (187, 261, 0, "experience", 24),
    ],
    "MP11826": [
        (0, 128, 1, "education", None),
        (129, 261, 1, "experience", 24),
        (262, 402, 2, "education", None),
        (403, 534, 2, "experience", 12),
    ],
    "MP11926": [
        (0, 229, 0, "education", None),
        (230, 334, 0, "condition", None),
    ],
    "MP12026": [
        (0, 105, 0, "education", None),
        (106, 184, 0, "experience", 12),
    ],
    "MP12126": [
        (0, 45, 0, "education", None),
        (46, 143, 0, "experience", 12),
    ],
    "MP12226": [
        (0, 74, 0, "education", None),
        (75, 230, 0, "training", None),
        (231, 288, 0, "licence", None),
        (289, 414, 0, "condition", None),
    ],
    "MP12326": [
        (0, 32, 1, "education", None),
        (33, 97, 2, "education", None),
        (98, 204, 2, "education", None),
        (205, 263, 0, "unresolved", None),
    ],
    "MP12426": [
        (0, 17, 1, "education", None),
        (18, 68, 1, "training", None),
        (69, 195, 2, "training", None),
    ],
    "MP12526": [
        (0, 43, 0, "education", None),
        (44, 161, 0, "experience", 24),
    ],
    "MP12626": [
        (0, 53, 0, "education", None),
        (54, 128, 0, "training", None),
        (129, 241, 0, "experience", 60),
    ],
    "MP12726": [
        (0, 48, 1, "education", None),
        (49, 101, 1, "education", None),
        (102, 159, 1, "licence", None),
        (160, 263, 2, "education", None),
    ],
    "MP12826": [
        (0, 80, 0, "education", None),
        (81, 170, 0, "experience", 24),
    ],
    "MP13026": [
        (0, 56, 0, "education", None),
        (57, 147, 0, "training", None),
        (148, 181, 0, "experience", 12),
    ],
    "MP13126": [
        (0, 56, 0, "licence", None),
        (57, 155, 0, "skill", None),
        (156, 218, 0, "experience", 36),
        (219, 244, 0, "education", None),
    ],
    "MP13226": [
        (0, 56, 0, "licence", None),
        (57, 153, 0, "skill", None),
        (154, 219, 0, "experience", 36),
        (220, 247, 0, "education", None),
    ],
    "MP13326": [
        (0, 39, 1, "education", None),
        (40, 95, 1, "experience", 12),
        (96, 130, 2, "education", None),
    ],
    "MP13426": [
        (0, 16, 1, "education", None),
        (17, 60, 2, "education", None),
        (61, 136, 2, "education", None),
        (137, 186, 0, "preference", None),
    ],
    "MP13526": [
        (0, 66, 0, "education", None),
        (67, 170, 0, "training", None),
        (171, 215, 0, "skill", None),
    ],
    "MP13626": [
        (0, 43, 0, "education", None),
        (44, 153, 0, "training", None),
        (154, 216, 0, "experience", 12),
        (217, 249, 0, "preference", None),
    ],
    "MP13726": [
        (0, 88, 1, "unresolved", None),
        (89, 102, 2, "education", None),
        (103, 160, 2, "experience", 60),
    ],
    "MP13826": [
        (0, 54, 0, "unresolved", None),
    ],
    "MP13926": [
        (0, 57, 0, "education", None),
        (58, 148, 0, "experience", 12),
    ],
    "MP14026": [
        (0, 143, 0, "education", None),
    ],
}
