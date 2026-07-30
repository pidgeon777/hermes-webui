from api.routes import _turn_window_start_index


class CountingSequence:
    def __init__(self, rows):
        self.rows = rows
        self.reads = 0

    def __len__(self):
        return len(self.rows)

    def __getitem__(self, index):
        self.reads += 1
        return self.rows[index]


def test_turn_start_scan_cost_depends_on_tail_page_not_full_history():
    rows = []
    for _ in range(10_000):
        rows.append({"role": "user"})
        rows.extend({"role": "assistant"} for _ in range(9))
    sequence = CountingSequence(rows)

    start = _turn_window_start_index(sequence, len(sequence), turn_limit=5)

    assert start == len(rows) - 50
    assert sequence.reads <= 50


def test_turn_start_scan_handles_legacy_history_without_user_rows():
    sequence = CountingSequence([{"role": "assistant"}] * 100)

    assert _turn_window_start_index(sequence, len(sequence), turn_limit=5) == 0
    assert sequence.reads == 100
