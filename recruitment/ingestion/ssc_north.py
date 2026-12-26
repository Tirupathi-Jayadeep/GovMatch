"""SSC Phase XIV northern and southern regional annotations for source review.

Each tuple is (start, exclusive end, scope, kind, experience months) in the
whitespace-normalized, hash-verified subject. Scope zero is common. Durations
are local requirements, never sums across clauses or alternatives.
"""

RULES = {
    "NR10126": [
        (0, 114, 0, "education", None),
    ],
    "NR10226": [
        (0, 67, 0, "education", None),
        (68, 148, 0, "licence", None),
        (149, 216, 0, "experience", 36),
        (217, 309, 0, "training", None),
        (310, 336, 0, "skill", None),
    ],
    "NR10526": [
        (0, 91, 0, "education", None),
        (92, 185, 0, "training", None),
    ],
    "NR10626": [
        (0, 113, 1, "education", None),
        (114, 223, 2, "education", None),
    ],
    "NR10726": [
        (0, 162, 0, "education", None),
    ],
    "NR11026": [
        (0, 19, 0, "education", None),
        (20, 62, 0, "training", None),
        (63, 98, 0, "experience", 12),
        (99, 230, 0, "skill", None),
    ],
    # Third alternative contains an ambiguous trade certificate or service condition.
    "NR11126": [
        (0, 52, 1, "education", None),
        (53, 195, 1, "training", None),
        (196, 368, 1, "experience", 60),
        (369, 423, 2, "education", None),
        (424, 622, 2, "licence", None),
        (623, 794, 2, "experience", 60),
        (795, 1130, 3, "unresolved", None),
        (1131, 1185, 4, "education", None),
        (1186, 1558, 4, "experience", 60),
    ],
    "NR11226": [
        (0, 24, 0, "education", None),
        (25, 243, 0, "training", None),
    ],
    "NR11626": [
        (0, 56, 0, "licence", None),
        (57, 155, 0, "skill", None),
        (156, 220, 0, "experience", 36),
        (221, 285, 0, "education", None),
    ],
    "NR11726": [
        (0, 66, 1, "education", None),
        (67, 162, 2, "education", None),
        (163, 230, 2, "experience", 24),
    ],
    "NR11826": [
        (0, 116, 0, "education", None),
        (117, 349, 0, "experience", 24),
    ],
    "NR11926": [
        (0, 133, 0, "education", None),
        (134, 269, 0, "skill", None),
    ],
    "NR12126": [
        (0, 75, 0, "licence", None),
        (76, 180, 0, "skill", None),
        (181, 250, 0, "experience", 36),
        (251, 297, 0, "education", None),
    ],
    "NR12226": [
        (0, 37, 0, "education", None),
        (38, 118, 0, "training", None),
    ],
    "NR12326": [
        (0, 117, 1, "education", None),
        (118, 208, 2, "education", None),
        (209, 249, 0, "condition", None),
    ],
    "NR12426": [
        (0, 195, 1, "education", None),
        (196, 254, 2, "education", None),
        (255, 294, 0, "condition", None),
        (295, 416, 0, "experience", 12),
    ],
    "NR12626": [
        (0, 82, 0, "education", None),
        (83, 147, 1, "experience", 36),
        (148, 244, 2, "experience", 36),
    ],
    # Confirm whether the museum experience replaces just the second item.
    "NR12726": [
        (0, 83, 0, "mixed", None),
        (84, 172, 1, "education", None),
        (173, 285, 2, "experience", 24),
    ],
    "NR12926": [
        (0, 75, 0, "education", None),
        (76, 138, 0, "licence", None),
        (139, 188, 0, "experience", 60),
    ],
    "NR13026": [
        (0, 44, 0, "education", None),
        (45, 148, 0, "training", None),
    ],
    "NR13726": [
        (0, 52, 0, "education", None),
        (53, 169, 0, "education", None),
        (170, 263, 0, "training", None),
    ],
    # NR14726–NR15226 share the teaching requirement across language routes.
    "NR14726": [
        (0, 168, 0, "education", None),
        (169, 350, 1, "education", None),
        (351, 393, 2, "education", None),
        (394, 541, 0, "experience", 12),
    ],
    "NR14826": [
        (0, 172, 0, "education", None),
        (173, 354, 1, "education", None),
        (355, 397, 2, "education", None),
        (398, 545, 0, "experience", 12),
    ],
    "NR14926": [
        (0, 167, 0, "education", None),
        (168, 349, 1, "education", None),
        (350, 392, 2, "education", None),
        (393, 540, 0, "experience", 12),
    ],
    "NR15026": [
        (0, 171, 0, "education", None),
        (172, 353, 1, "education", None),
        (354, 396, 2, "education", None),
        (397, 544, 0, "experience", 12),
    ],
    "NR15126": [
        (0, 172, 0, "education", None),
        (173, 354, 1, "education", None),
        (355, 397, 2, "education", None),
        (398, 545, 0, "experience", 12),
    ],
    "NR15226": [
        (0, 167, 0, "education", None),
        (168, 349, 1, "education", None),
        (350, 392, 2, "education", None),
        (393, 540, 0, "experience", 12),
    ],
    "NR15326": [
        (0, 116, 0, "education", None),
        (117, 339, 0, "experience", 24),
    ],
    "NR15426": [
        (0, 61, 0, "education", None),
        (62, 221, 0, "experience", 24),
    ],
    "NR15526": [
        (0, 160, 0, "education", None),
        (161, 519, 0, "experience", 24),
    ],
    "NR15626": [
        (0, 53, 1, "education", None),
        (54, 430, 1, "experience", 24),
        (431, 596, 2, "education", None),
    ],
    "NR18726": [
        (0, 116, 0, "education", None),
        (117, 352, 0, "experience", 24),
    ],
    "NR18826": [
        (0, 116, 0, "education", None),
        (117, 179, 0, "experience", 24),
    ],
    "NR18926": [
        (0, 61, 0, "education", None),
        (62, 211, 0, "experience", 24),
    ],
    "NR19026": [
        (0, 19, 0, "education", None),
        (20, 62, 0, "training", None),
        (63, 165, 0, "experience", 24),
        (166, 258, 0, "skill", None),
    ],
    "NR19226": [
        (0, 73, 1, "education", None),
        (74, 163, 2, "training", None),
        (164, 371, 0, "skill", None),
    ],
    "NR19326": [
        (0, 128, 0, "training", None),
        (129, 191, 0, "licence", None),
        (192, 402, 0, "skill", None),
    ],
    "NR19426": [
        (0, 59, 0, "education", None),
        (60, 276, 0, "experience", 24),
    ],
    "NR21326": [
        (0, 110, 0, "education", None),
        (111, 221, 0, "physical", None),
        (222, 626, 0, "physical", None),
        (627, 752, 0, "condition", None),
        (753, 980, 0, "physical", None),
        (981, 1377, 0, "physical", None),
        (1378, 1703, 0, "physical", None),
        (1704, 1809, 0, "condition", None),
    ],
    "NR21426": [
        (0, 151, 0, "education", None),
        (152, 262, 0, "physical", None),
        (263, 667, 0, "physical", None),
        (668, 793, 0, "condition", None),
        (794, 1021, 0, "physical", None),
        (1022, 1333, 0, "physical", None),
        (1334, 1573, 0, "physical", None),
        (1574, 1679, 0, "condition", None),
    ],
    "NR21526": [
        (0, 26, 0, "education", None),
        (27, 127, 0, "licence", None),
        (128, 225, 0, "skill", None),
        (226, 288, 0, "experience", 36),
        (289, 375, 0, "skill", None),
    ],
    "SR10426": [
        (0, 66, 0, "education", None),
        (67, 110, 0, "experience", 24),
    ],
    "SR10526": [
        (0, 48, 1, "education", None),
        (49, 101, 1, "education", None),
        (102, 159, 1, "licence", None),
        (160, 262, 2, "education", None),
    ],
    "SR10626": [
        (0, 31, 0, "education", None),
        (32, 102, 0, "skill", None),
    ],
    "SR10726": [
        (0, 67, 0, "education", None),
        (68, 125, 0, "skill", None),
    ],
    "SR10826": [
        (0, 51, 0, "education", None),
        (52, 162, 0, "licence", None),
        (163, 189, 0, "skill", None),
    ],
    "SR10926": [
        (0, 50, 0, "education", None),
        (51, 76, 0, "skill", None),
        (77, 137, 0, "training", None),
    ],
    "SR11026": [
        (0, 50, 0, "education", None),
        (51, 76, 0, "skill", None),
        (77, 124, 0, "experience", 12),
    ],
    "SR11126": [
        (0, 51, 0, "education", None),
        (52, 157, 0, "licence", None),
        (158, 254, 0, "experience", 24),
    ],
    "SR11226": [
        (0, 51, 0, "education", None),
        (52, 143, 0, "licence", None),
        (144, 235, 0, "experience", 24),
    ],
    "SR11326": [
        (0, 51, 0, "education", None),
        (52, 122, 0, "experience", 24),
    ],
    "SR11426": [
        (0, 44, 0, "education", None),
        (45, 112, 0, "training", None),
        (113, 260, 0, "training", None),
        (261, 307, 0, "experience", 12),
    ],
    "SR11526": [
        (0, 44, 0, "education", None),
        (45, 118, 0, "experience", 12),
    ],
    "SR11626": [
        (0, 60, 0, "education", None),
        (61, 236, 0, "training", None),
        (237, 270, 0, "experience", 12),
    ],
    "SR11726": [
        (0, 289, 1, "education", None),
        (290, 386, 1, "experience", 24),
        (387, 689, 2, "education", None),
        (690, 785, 2, "experience", 12),
    ],
    # Within route one, either education option precedes the same service clause.
    "SR12626": [
        (0, 227, 1, "education", None),
        (228, 419, 1, "experience", 60),
        (420, 644, 2, "education", None),
        (645, 830, 2, "skill", None),
        (831, 859, 2, "experience", 36),
    ],
    "SR12726": [
        (0, 19, 0, "education", None),
        (20, 253, 0, "training", None),
        (254, 414, 1, "experience", 36),
        (415, 482, 2, "experience", 24),
    ],
    "SR12826": [
        (0, 63, 0, "licence", None),
        (64, 161, 0, "skill", None),
        (162, 227, 0, "experience", 36),
        (228, 276, 0, "education", None),
    ],
    "SR12926": [
        (0, 59, 0, "education", None),
        (60, 157, 0, "experience", 24),
        (158, 211, 0, "skill", None),
    ],
    "SR13126": [
        (0, 111, 0, "education", None),
        (112, 262, 0, "training", None),
    ],
    "SR13226": [
        (0, 113, 0, "education", None),
        (114, 259, 0, "training", None),
    ],
    "SR13526": [
        (0, 113, 0, "education", None),
        (114, 330, 0, "experience", 24),
    ],
    "SR13626": [
        (0, 58, 0, "education", None),
        (59, 275, 0, "skill", None),
    ],
    "SR13926": [
        (0, 90, 0, "education", None),
        (91, 224, 0, "condition", None),
    ],
    "SR14026": [
        (0, 78, 1, "education", None),
        (79, 140, 2, "education", None),
        (141, 223, 2, "training", None),
        (224, 302, 3, "education", None),
        (303, 374, 0, "experience", 12),
    ],
    # The shared handloom year is included within each route's duration.
    "SR14126": [
        (0, 43, 1, "education", None),
        (44, 125, 2, "education", None),
        (126, 168, 0, "condition", None),
        (169, 242, 1, "experience", 24),
        (243, 278, 2, "experience", 36),
        (279, 358, 0, "condition", None),
        (359, 983, 0, "experience", 12),
    ],
    "SR14226": [
        (0, 211, 1, "education", None),
        (212, 578, 1, "experience", 24),
        (579, 705, 2, "education", None),
        (706, 809, 2, "education", None),
        (810, 1165, 2, "experience", 24),
    ],
    "SR14326": [
        (0, 92, 0, "education", None),
        (93, 187, 0, "skill", None),
    ],
    "SR14426": [
        (0, 46, 0, "education", None),
        (47, 118, 0, "training", None),
    ],
    "SR14526": [
        (0, 84, 1, "education", None),
        (85, 165, 1, "training", None),
        (166, 291, 1, "experience", 12),
        (292, 312, 2, "education", None),
    ],
    "SR14626": [
        (0, 99, 0, "education", None),
        (100, 203, 0, "licence", None),
    ],
    "SR14726": [
        (0, 117, 0, "education", None),
    ],
}
