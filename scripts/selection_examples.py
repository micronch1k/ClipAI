"""Synthetic selection cases shared by tests and local benchmarks."""

QA = [
    "Why did our camera footage flicker?",
    "Changing exposure confused the camera sensor.",
    "Instead, fixed exposure kept our camera footage stable.",
]
CASES = {
    "answer": (QA, 1),
    "two sentence solution": (
        [
            "Почему батарея быстро разряжается?",
            "Оказывается, батарея разряжается из-за фонового приложения.",
        ],
        1,
    ),
    "agenda": ([QA[0], "In this video we'll discuss camera exposure.", QA[-1]], 0),
    "agenda ru": ([QA[0], "В этом видео я расскажу про camera exposure.", QA[-1]], 0),
    "teaser": (QA[:2] + ["Instead, the camera exposure trick comes up later, find out later."], 0),
    "promotion": ([QA[0], "Subscribe for camera exposure tips.", QA[-1]], 0),
    "repeated filler": (
        ["Camera exposure camera exposure."] * 2 + ["Instead, camera exposure camera exposure."],
        0,
    ),
    "missing qualification": (QA + ["But only in daylight."], 0),
    "duplicate": (QA + QA, 1),
    "late answer": (["Moving on to unrelated details."] * 45 + QA, 1),
}


def units(lines):
    return [
        dict(id=i, start=i * 5000, end=(i + 1) * 5000, density=0.85, text=t) for i, t in enumerate(lines)
    ]
