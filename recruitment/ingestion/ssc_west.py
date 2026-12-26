"""SSC Phase XIV western region clause offsets into pinned, whitespace-normalized text.

Scope zero is shared. KK11526 and WR13626 have unclear experience scope.
KK11026, WR10126 and WR12126 have uncertain wording. KK14326 may be incomplete.
"""

RULES = {
    "KK10126": [
        (0, 119, 0, "education", None),
        (120, 218, 0, "experience", 24),
    ],
    "KK10226": [
        (0, 49, 0, "education", None),
        (50, 161, 0, "experience", 60),
        (162, 347, 0, "skill", None),
        (348, 401, 0, "skill", None),
        (402, 465, 0, "condition", None),
    ],
    "KK10426": [
        (0, 141, 1, "education", None),
        (142, 187, 2, "education", None),
        (188, 231, 0, "condition", None),
    ],
    "KK10526": [
        (0, 131, 0, "education", None),
        (132, 324, 0, "experience", 24),
    ],
    "KK10626": [
        (0, 183, 0, "education", None),
    ],
    "KK10726": [
        (0, 122, 0, "education", None),
    ],
    "KK10826": [
        (0, 49, 0, "education", None),
        (50, 189, 0, "experience", 60),
    ],
    "KK10926": [
        (0, 50, 0, "education", None),
        (51, 216, 0, "skill", None),
        (217, 269, 0, "skill", None),
        (270, 305, 0, "condition", None),
    ],
    "KK11026": [
        (0, 76, 1, "education", None),
        (77, 174, 2, "unresolved", None),
        (175, 261, 3, "unresolved", None),
        (262, 347, 0, "experience", 24),
    ],
    "KK11226": [
        (0, 50, 0, "education", None),
        (51, 199, 0, "experience", 24),
    ],
    "KK11326": [
        (0, 85, 1, "education", None),
        (86, 217, 1, "experience", 24),
        (218, 287, 2, "education", None),
    ],
    "KK11526": [
        (0, 190, 0, "unresolved", None),
    ],
    "KK11626": [
        (0, 116, 0, "education", None),
    ],
    "KK11726": [
        (0, 124, 0, "education", None),
        (125, 298, 0, "experience", 36),
    ],
    "KK11826": [
        (0, 65, 0, "education", None),
        (66, 139, 0, "experience", 24),
        (140, 282, 0, "condition", None),
    ],
    "KK11926": [
        (0, 39, 0, "education", None),
        (40, 281, 1, "experience", 24),
        (282, 549, 2, "experience", 24),
    ],
    "KK12026": [
        (0, 40, 0, "education", None),
        (41, 154, 0, "training", None),
    ],
    "KK12126": [
        (0, 66, 0, "education", None),
        (67, 123, 0, "skill", None),
        (124, 294, 0, "skill", None),
    ],
    "KK12226": [
        (0, 31, 0, "education", None),
        (32, 101, 0, "skill", None),
        (102, 159, 0, "skill", None),
    ],
    "KK12326": [
        (0, 36, 0, "education", None),
        (37, 243, 0, "experience", 12),
    ],
    "KK12426": [
        (0, 16, 0, "education", None),
        (17, 119, 0, "training", None),
    ],
    "KK12626": [
        (0, 82, 0, "education", None),
        (83, 142, 0, "experience", 24),
    ],
    "KK12826": [
        (0, 100, 0, "education", None),
        (101, 294, 0, "education", None),
    ],
    "KK12926": [
        (0, 323, 0, "education", None),
        (324, 467, 0, "experience", 24),
    ],
    "KK13026": [
        (0, 299, 0, "education", None),
        (300, 414, 0, "experience", 24),
    ],
    "KK13126": [
        (0, 136, 0, "education", None),
        (137, 371, 0, "experience", 24),
    ],
    "KK13226": [
        (0, 59, 0, "education", None),
        (60, 179, 0, "skill", None),
        (180, 470, 0, "condition", None),
    ],
    "KK13326": [
        (0, 57, 0, "education", None),
        (58, 195, 0, "experience", 12),
        (196, 269, 0, "education", None),
    ],
    "KK13426": [
        (0, 155, 1, "education", None),
        (156, 304, 2, "education", None),
    ],
    "KK13626": [
        (0, 52, 1, "education", None),
        (53, 306, 1, "experience", 24),
        (307, 464, 2, "education", None),
    ],
    "KK13726": [
        (0, 179, 1, "education", None),
        (180, 316, 2, "education", None),
    ],
    "KK13826": [
        (0, 31, 0, "education", None),
        (32, 101, 0, "skill", None),
        (102, 153, 0, "skill", None),
    ],
    "KK13926": [
        (0, 230, 1, "education", None),
        (231, 578, 2, "education", None),
    ],
    "KK14026": [
        (0, 57, 0, "education", None),
        (58, 96, 0, "skill", None),
        (97, 156, 0, "experience", 12),
    ],
    "KK14126": [
        (0, 56, 0, "education", None),
        (57, 146, 0, "experience", 12),
    ],
    "KK14226": [
        (0, 105, 0, "education", None),
    ],
    "KK14326": [
        (0, 8, 0, "unresolved", None),
    ],
    "NW10126": [
        (0, 100, 0, "education", None),
    ],
    "NW10326": [
        (0, 144, 1, "education", None),
        (145, 195, 2, "education", None),
        (196, 240, 0, "condition", None),
    ],
    "NW10426": [
        (0, 153, 0, "education", None),
    ],
    "NW10526": [
        (0, 66, 1, "education", None),
        (67, 109, 2, "education", None),
        (110, 152, 0, "condition", None),
    ],
    "NW10626": [
        (0, 65, 0, "education", None),
        (66, 322, 0, "training", None),
    ],
    "NW10726": [
        (0, 44, 0, "education", None),
        (45, 347, 0, "training", None),
    ],
    "NW10926": [
        (0, 67, 0, "education", None),
        (68, 148, 0, "licence", None),
        (149, 215, 0, "experience", 36),
        (216, 310, 0, "training", None),
        (311, 336, 0, "skill", None),
    ],
    "NW11026": [
        (0, 117, 0, "education", None),
        (118, 333, 0, "experience", 24),
    ],
    "NW11126": [
        (0, 64, 0, "education", None),
        (65, 139, 0, "education", None),
    ],
    "NW11226": [
        (0, 58, 0, "education", None),
        (59, 173, 0, "condition", None),
    ],
    "NW11326": [
        (0, 58, 1, "education", None),
        (59, 98, 2, "education", None),
        (99, 128, 0, "condition", None),
        (129, 205, 0, "experience", 12),
    ],
    "NW11426": [
        (0, 58, 0, "education", None),
        (59, 146, 0, "condition", None),
    ],
    "NW11526": [
        (0, 84, 0, "education", None),
        (85, 166, 0, "skill", None),
        (167, 228, 0, "skill", None),
    ],
    "NW11626": [
        (0, 158, 1, "education", None),
        (159, 409, 2, "education", None),
        (410, 618, 3, "education", None),
        (619, 817, 4, "education", None),
        (818, 996, 4, "training", None),
    ],
    "NW11726": [
        (0, 58, 0, "education", None),
        (59, 120, 0, "education", None),
        (121, 289, 0, "skill", None),
    ],
    "NW11826": [
        (0, 58, 0, "education", None),
        (59, 120, 0, "education", None),
        (121, 227, 0, "skill", None),
    ],
    "NW11926": [
        (0, 59, 0, "education", None),
        (60, 121, 0, "education", None),
        (122, 229, 0, "skill", None),
    ],
    "NW12026": [
        (0, 59, 0, "education", None),
        (60, 121, 0, "education", None),
        (122, 229, 0, "skill", None),
    ],
    "NW12126": [
        (0, 59, 0, "education", None),
        (60, 121, 0, "education", None),
        (122, 229, 0, "skill", None),
    ],
    "NW12226": [
        (0, 59, 0, "education", None),
        (60, 121, 0, "education", None),
        (122, 229, 0, "skill", None),
    ],
    "NW12326": [
        (0, 59, 0, "education", None),
        (60, 121, 0, "education", None),
        (122, 229, 0, "skill", None),
    ],
    "NW12426": [
        (0, 59, 0, "education", None),
        (60, 121, 0, "education", None),
        (122, 229, 0, "skill", None),
    ],
    "NW12526": [
        (0, 59, 0, "education", None),
        (60, 121, 0, "education", None),
        (122, 229, 0, "skill", None),
    ],
    "NW12626": [
        (0, 59, 0, "education", None),
        (60, 119, 0, "training", None),
        (120, 237, 0, "experience", 36),
    ],
    "NW12726": [
        (0, 66, 0, "education", None),
        (67, 137, 0, "training", None),
    ],
    "NW12826": [
        (0, 40, 1, "education", None),
        (41, 99, 2, "education", None),
        (100, 155, 2, "education", None),
        (156, 259, 0, "experience", 36),
    ],
    "NW12926": [
        (0, 90, 0, "education", None),
        (91, 183, 0, "training", None),
    ],
    "NW13026": [
        (0, 31, 1, "education", None),
        (32, 101, 2, "education", None),
        (102, 166, 3, "education", None),
        (167, 211, 0, "condition", None),
    ],
    "NW13126": [
        (0, 40, 1, "education", None),
        (41, 119, 2, "education", None),
        (120, 194, 3, "education", None),
        (195, 239, 0, "condition", None),
    ],
    "NW13226": [
        (0, 64, 1, "education", None),
        (65, 139, 2, "education", None),
        (140, 183, 0, "condition", None),
    ],
    "NW13326": [
        (0, 117, 0, "education", None),
        (118, 339, 0, "experience", 24),
    ],
    "WR10126": [
        (0, 32, 1, "unresolved", None),
        (33, 44, 2, "training", None),
    ],
    "WR10226": [
        (0, 66, 0, "education", None),
        (67, 223, 0, "training", None),
    ],
    "WR10326": [
        (0, 66, 0, "education", None),
        (67, 233, 0, "training", None),
    ],
    "WR10426": [
        (0, 70, 0, "education", None),
        (71, 106, 0, "skill", None),
        (107, 174, 0, "licence", None),
        (175, 246, 0, "experience", 36),
    ],
    "WR10726": [
        (0, 92, 0, "education", None),
    ],
    "WR11926": [
        (0, 43, 0, "education", None),
        (44, 151, 0, "training", None),
    ],
    "WR12026": [
        (0, 82, 0, "education", None),
        (83, 205, 0, "experience", 36),
    ],
    "WR12126": [
        (0, 188, 1, "education", None),
        (189, 289, 2, "unresolved", None),
    ],
    "WR12226": [
        (0, 78, 1, "education", None),
        (79, 296, 1, "experience", 24),
        (297, 637, 2, "education", None),
        (638, 727, 3, "education", None),
    ],
    "WR12426": [
        (0, 45, 0, "education", None),
        (46, 168, 0, "training", None),
    ],
    "WR12526": [
        (0, 80, 0, "education", None),
        (81, 210, 0, "experience", 24),
    ],
    "WR12726": [
        (0, 43, 0, "education", None),
        (44, 224, 0, "training", None),
    ],
    "WR12826": [
        (0, 43, 0, "education", None),
        (44, 100, 0, "licence", None),
        (101, 323, 0, "training", None),
    ],
    "WR12926": [
        (0, 42, 1, "education", None),
        (43, 89, 2, "education", None),
        (90, 174, 2, "training", None),
        (175, 222, 3, "education", None),
        (223, 321, 3, "training", None),
        (322, 373, 0, "licence", None),
        (374, 997, 0, "physical", None),
        (998, 1407, 0, "physical", None),
    ],
    "WR13026": [
        (0, 115, 1, "education", None),
        (116, 353, 2, "education", None),
    ],
    "WR13126": [
        (0, 41, 0, "education", None),
        (42, 130, 0, "experience", 36),
    ],
    "WR13326": [
        (0, 62, 1, "education", None),
        (63, 125, 1, "education", None),
        (126, 226, 1, "experience", 24),
        (227, 324, 2, "education", None),
        (325, 453, 2, "experience", 12),
    ],
    "WR13426": [
        (0, 24, 0, "education", None),
        (25, 81, 0, "licence", None),
        (82, 180, 0, "skill", None),
        (181, 239, 0, "experience", 36),
    ],
    "WR13526": [
        (0, 43, 1, "education", None),
        (44, 94, 1, "education", None),
        (95, 154, 1, "licence", None),
        (155, 258, 2, "education", None),
    ],
    "WR13626": [
        (0, 189, 0, "unresolved", None),
    ],
    "WR13726": [
        (0, 54, 0, "licence", None),
        (55, 116, 0, "education", None),
        (117, 213, 0, "skill", None),
        (214, 280, 0, "experience", 36),
    ],
    "WR13926": [
        (0, 133, 1, "education", None),
        (134, 297, 2, "education", None),
        (298, 486, 0, "experience", 24),
    ],
    "WR14126": [
        (0, 99, 1, "education", None),
        (100, 169, 2, "education", None),
        (170, 294, 2, "education", None),
        (295, 477, 0, "experience", 24),
    ],
    "WR14226": [
        (0, 205, 1, "education", None),
        (206, 298, 2, "education", None),
        (299, 345, 3, "education", None),
        (346, 541, 3, "experience", 24),
    ],
    "WR14326": [
        (0, 50, 0, "education", None),
        (51, 199, 0, "experience", 24),
    ],
    "WR14426": [
        (0, 124, 0, "education", None),
        (125, 298, 0, "experience", 36),
    ],
    "WR14526": [
        (0, 137, 1, "education", None),
        (138, 308, 1, "experience", 12),
        (309, 444, 2, "education", None),
        (445, 618, 2, "experience", 36),
    ],
    "WR14626": [
        (0, 182, 0, "education", None),
        (183, 458, 0, "experience", 12),
    ],
}
