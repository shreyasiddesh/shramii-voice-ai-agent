"""The eight assignment test cases: (number, behaviour, visit id, script)."""
CASES = [
    (1, "Presses 7", "V04", {"keys": ["7", "7", "7"]}),
    (2, "Does not answer", "V05", {"keys": []}),
    (3, "Presses 1, then says 'Actually, I will not be home'", "V06",
     {"keys": ["1"], "replies": ["Actually, I will not be home"]}),
    (4, "Says 'Come sometime after lunch, maybe'", "V07",
     {"keys": ["3"], "replies": ["AC is not cooling", "Opposite the city library",
                                 "Come sometime after lunch, maybe", "not sure"]}),
    (5, "Asks for a slot that is already full", "V09",
     {"keys": ["3"], "replies": ["AC is leaking water", "Behind the metro station", "Tomorrow 9 to 11", "2 to 4"]}),
    (6, "Reports a burning smell", "V08",
     {"keys": ["1"], "replies": ["There is a burning smell from the fridge"]}),
    (7, "Asks 'How much will the repair cost?'", "V02",
     {"keys": ["1"], "replies": ["How much will the repair cost?", "Fridge is not cooling",
                                 "Near the Hanuman temple", "9 to 11"]}),
    (8, "Says 'Do not call me again'", "V10", {"keys": ["1"], "replies": ["Do not call me again"]}),
]
