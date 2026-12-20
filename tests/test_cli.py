import pytest

from pebble_cli.cli import build_parser, packets_for, run
from pebble_cli.colors import expand_colors, parse_color


class FakeDevice:
    def __init__(self, replies=()):
        self.sent = []
        self.replies = list(replies)
        self.closed = False

    def write(self, data):
        self.sent.append(data)

    def read(self, timeout_ms):
        return self.replies.pop(0) if self.replies else None

    def close(self):
        self.closed = True


def parse(*argv):
    return build_parser().parse_args(list(argv))


@pytest.mark.parametrize("text,rgb", [
    ("#ff8000", (255, 128, 0)), ("00FF00", (0, 255, 0)), ("#f00", (255, 0, 0)), ("Blue", (0, 0, 255)),
])
def test_parse_color(text, rgb):
    assert parse_color(text) == rgb


def test_parse_color_rejects_garbage():
    with pytest.raises(ValueError):
        parse_color("nope")


def test_expand_one_and_gradient():
    assert expand_colors([(1, 2, 3)]) == [(1, 2, 3)] * 5
    g = expand_colors([(0, 0, 0), (200, 100, 0)])
    assert g[0] == (0, 0, 0) and g[-1] == (200, 100, 0) and g[2] == (100, 50, 0)
    with pytest.raises(ValueError):
        expand_colors([(0, 0, 0)] * 6)


def test_color_command_sequence():
    pkts, reply = packets_for(parse("color", "red", "-s", "3"))
    assert not reply
    assert [x[5] for x in pkts] == [0x25, 0x29, 0x2D, 0x2B]
    assert pkts[1][6:8] == bytes([3, 0x03])  # slot 3 = Static
    assert pkts[3][9:13] == bytes([0xFF, 0, 0, 255])


def test_effect_with_speed():
    pkts, _ = packets_for(parse("effect", "0B", "--speed", "500"))
    assert [x[5] for x in pkts] == [0x25, 0x29, 0x2D, 0x2B]
    assert pkts[1][6:8] == bytes([6, 0x0B])


def test_run_sends_and_reads_replies(capsys):
    dev = FakeDevice(replies=[bytes([0x03, 0x6A, 0x3A, 0x09]) + bytes(60)])
    assert run(parse("effects"), opener=lambda i: dev) == 0
    assert dev.sent[0][5] == 0x21 and dev.closed
    assert "03 6A 3A 09" in capsys.readouterr().out


def test_dry_run_prints(capsys):
    assert run(parse("-n", "off")) == 0
    assert capsys.readouterr().out.strip() == "03 6A 3A 02 00 25 00 ..."


def test_bad_slot_rejected():
    with pytest.raises(SystemExit):
        parse("slot", "7")


def test_audio_command_selects_peak_meter():
    pkts, _ = packets_for(parse("audio"))
    assert [x[5] for x in pkts] == [0x25, 0x29, 0x2D]
    assert pkts[1][6:8] == bytes([6, 0x0A])


@pytest.mark.parametrize("text,eid", [("peak-meter", 0x0A), ("PeakMeter", 0x0A), ("color-cycle", 0x01), ("0b", 0x0B)])
def test_effect_by_name_or_hex(text, eid):
    pkts, _ = packets_for(parse("effect", text))
    assert pkts[1][7] == eid


def test_unknown_effect_name_rejected():
    with pytest.raises(SystemExit):
        parse("effect", "disco")


def test_brightness_percent():
    pkts, _ = packets_for(parse("brightness", "100"))
    assert pkts[0][5:7] == bytes([0x27, 0xFF])
    pkts, _ = packets_for(parse("brightness", "0%"))
    assert pkts[0][5:7] == bytes([0x27, 0x00])
    with pytest.raises(SystemExit):
        parse("brightness", "101")


def test_direction_and_color2_commands():
    pkts, _ = packets_for(parse("direction", "bottom-to-top", "-s", "2"))
    assert pkts[0][5:10] == bytes([0x2B, 2, 0x04, 4, 0])
    pkts, _ = packets_for(parse("color2", "blue"))
    assert pkts[0][5:13] == bytes([0x2B, 6, 0x02, 0x01, 0xFF, 0xFF, 0, 0])


def test_effect_with_direction_and_color2():
    pkts, _ = packets_for(parse("effect", "morph", "--color2", "red", "--direction", "left-to-right"))
    assert [x[7] for x in pkts[3:]] == [0x04, 0x02]


def test_effect_with_colors():
    pkts, _ = packets_for(parse("effect", "morph", "--color", "red", "--color2", "blue"))
    assert [x[7] for x in pkts[3:]] == [0x01, 0x02]
    assert pkts[3][3] == 8  # 1-colour form
    assert pkts[3][9:13] == bytes([0xFF, 0, 0, 255])
    pkts, _ = packets_for(parse("effect", "wave", "--color", "red", "blue"))
    assert pkts[3][3] == 24  # 5-colour form
