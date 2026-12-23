"""Auto-marked checks on the workbook exhibits. Answers are computed here from the printed data,
never typed by hand, and stay on the server."""
import math
import struct
from datetime import date, datetime, timedelta, timezone

GIB = 2**30


def num(no, text, answer, tol=0, unit=""):
    return {"no": no, "kind": "number", "text": text + (f" ({unit})" if unit else ""), "answer": answer, "tol": tol}


def txt(no, text, *accepted):
    return {"no": no, "kind": "text", "text": text, "answer": list(accepted)}


def mcq(no, text, options, answer):
    return {"no": no, "kind": "choice", "text": text, "options": options, "answer": answer}


def _t(s):
    return datetime.strptime(s, "%H:%M:%S")


def _secs(a, b):
    return int((_t(b) - _t(a)).total_seconds())


def _ex13():
    day = 6_200_000 * 310 + 900_000 * 190
    keep = 32 * GIB / day
    return [num("1", "Combined daily log volume", day, 0, "bytes"),
            num("2", "Days held on the real 32 GiB partition", keep, 0.05, "days, 2 d.p."),
            num("3", "Days held if the partition were 32,000,000,000 bytes", 32e9 / day, 0.05, "days, 2 d.p."),
            txt("4", "Can the 17 August login still be found on 3 November? (yes/no)", "no"),
            num("5", "Partition size needed for 90 days, rounded up", math.ceil(90 * day / GIB), 0, "GiB")]


def _ex15():
    return [num("1", "Seconds from SIM swap (converted to UTC) to new-device registration", _secs("13:42:09", "13:49:51"), 0, "s"),
            num("2", "Seconds from SIM swap to the transfer", _secs("13:42:09", "13:55:30"), 0, "s"),
            mcq("3", "'a.salako performed the swap' is:", ["Fact", "Inference", "Not shown by the records"], "Inference"),
            mcq("4", "'The customer authorised nothing' is:", ["Fact", "Inference", "Not shown by the records"],
                "Not shown by the records")]


def _ex18():
    ev, today = date(2026, 10, 9), date(2026, 11, 2)
    mail, cctv, door = (ev + timedelta(d) for d in (30, 21, 60))
    return [txt("1", "Date the 9 October mail-gateway entry is deleted (YYYY-MM-DD)", mail.isoformat()),
            num("2", "Days remaining for the mail entry on 2 November", (mail - today).days, 0, "days"),
            txt("3", "Date the 9 October CCTV entry was deleted (YYYY-MM-DD)", cctv.isoformat()),
            num("4", "Days remaining for the door-system entry", (door - today).days, 0, "days"),
            mcq("5", "Which source should be captured first?",
                ["Cloud file-share log", "Powered-on laptop (RAM)", "Carrier call log", "Door system"],
                "Powered-on laptop (RAM)")]


def _ex21():
    r = [bytes.fromhex(h) for h in ("5458a5015 3bd03000c4e00bf".replace(" ", ""),
                                    "54584201" "40771b000c4e001b", "54589102" "d9da00000c5a0078")]
    le = lambda x: struct.unpack("<I", x[4:8])[0]
    bad = [f"R{i + 1}" for i, x in enumerate(r) if sum(x[:11]) % 256 != x[11]]
    return [txt("1", "Flag byte of R1 in binary (8 bits)", format(r[0][2], "08b")),
            num("2", "R1 amount", le(r[0]) / 100, 0.005, "GHS"),
            num("3", "R1 amount field wrongly read big-endian", struct.unpack(">I", r[0][4:8])[0], 0, "pesewas"),
            num("4", "R2 amount", le(r[1]) / 100, 0.005, "GHS"),
            num("5", "R1 terminal number (decimal)", int.from_bytes(r[0][8:10], "big")),
            txt("6", "Which record(s) fail the check byte? (e.g. R1, or none)", ", ".join(bad) or "none")]


def _ex24():
    s1, s3 = 0x00A36F3F - 0x00A31000 + 1, (0x00D1BC10 + 8) - 0x00D10000
    naive = 0x02A5D6C7 - 0x00E00000 + 1
    return [num("1", "Size of hit 1", s1, 0, "bytes"),
            num("2", "Clusters used by hit 1 (4,096-byte clusters)", math.ceil(s1 / 4096)),
            num("3", "Unused bytes in hit 1's last cluster", -s1 % 4096, 0, "bytes"),
            num("4", "Size of hit 3 (IEND type starts at 0x00D1BC10)", s3, 0, "bytes"),
            num("5", "True size of hit 2", 0x00C5A8B1 - 0x00C40000 + 1, 0, "bytes"),
            num("6", "Naive carve size of hit 4", naive, 0, "bytes")]


def _ex25():
    utc = timezone.utc
    a = datetime.fromtimestamp(1792176125250 / 1000, utc)
    b = datetime(2001, 1, 1, tzinfo=utc) + timedelta(seconds=813868927.5)
    c = datetime(1601, 1, 1, tzinfo=utc) + timedelta(microseconds=13436649731000000)
    ft = int.from_bytes(bytes.fromhex("0004ee239e5ddd01"), "little")
    d = datetime(1601, 1, 1, tzinfo=utc) + timedelta(microseconds=ft // 10)
    f = "%H:%M:%S"
    return [txt("1", "Item 1 (Unix milliseconds) as UTC time HH:MM:SS", a.strftime(f)),
            txt("2", "Item 2 (Cocoa seconds) as UTC time HH:MM:SS", b.strftime(f)),
            txt("3", "Item 3 (WebKit) as UTC time HH:MM:SS", c.strftime(f)),
            txt("4", "Item 4 (FILETIME) as UTC time HH:MM:SS", d.strftime(f))]


def _ex27():
    return [mcq("1", "172.32.1.9 is:", ["Private", "Public", "Link-local"], "Public"),
            mcq("2", "169.254.31.7 is:", ["Private", "Public", "Link-local"], "Link-local"),
            txt("3", "Broadcast address of 10.30.4.0/26", "10.30.4.63"),
            num("4", "Usable hosts in a /26", 2**6 - 2),
            txt("5", "Shortest form of 2001:0db8:0000:0000:0000:ff00:0042:8329", "2001:db8::ff00:42:8329")]


def _ex32():
    bps, spc, res, nf, fat, total, hidden = 512, 64, 32, 2, 3798, 31_116_288, 8192
    data = res + nf * fat
    csize = bps * spc
    return [num("1", "Cluster size", csize, 0, "bytes"),
            num("2", "Volume-relative start sector of the data region", data),
            num("3", "Absolute disk sector of the data region", hidden + data),
            num("4", "Absolute disk sector where cluster 5,000 begins", hidden + data + (5000 - 2) * spc),
            num("5", "Total slack of sales_note.txt (2,900 bytes)", csize - 2900, 0, "bytes"),
            num("6", "Number of data clusters", (total - data) // spc)]


def _ex33():
    e2 = int.from_bytes(bytes.fromhex("FF27DFE800000000"), "little")
    s2 = int.from_bytes(bytes.fromhex("0008100000000000"), "little")
    s3 = int.from_bytes(bytes.fromhex("00A4505D01000000"), "little")
    gap = s3 - e2 - 1
    return [txt("1", "MBR partition type byte (two hex digits)", "ee", "0xee"),
            num("2", "Sector count of entry #2 (Data-A)", e2 - s2 + 1),
            num("3", "Size of entry #2", (e2 - s2 + 1) * 512 / GIB, 0.01, "GiB"),
            num("4", "Unallocated sectors between entries 2 and 3", gap),
            num("5", "That gap in GiB", gap * 512 / GIB, 0.01, "GiB")]


def _ex36():
    return [num("1", "First-pass imaging time for drive B at 85 MB/s", 1_000_204_886_016 / 85e6 / 60, 1, "minutes"),
            num("2", "First-pass imaging time for drive C at 120 MB/s", 500_107_862_016 / 120e6 / 60, 1, "minutes"),
            num("3", "Maximum bytes at risk from 96 pending sectors", 96 * 512, 0, "bytes"),
            mcq("4", "First action for drive A (clicking, not detected):",
                ["Run a repair utility", "Stop powering it and refer to a recovery laboratory",
                 "Format it", "Image it with dd repeatedly"], "Stop powering it and refer to a recovery laboratory")]


def _ex52():
    n, rate, ver, seg, free = 3_750_748_848, 465e6, 540e6, 2 * GIB, 1_905_000_000_000
    size = n * 512
    return [num("1", "Source capacity", size, 0, "bytes"), num("2", "Last LBA", n - 1),
            num("3", "Acquisition plus verification time", (size / rate + size / ver) / 60, 1, "minutes"),
            num("4", "Number of 2 GiB segments", math.ceil(size / seg)),
            txt("5", "Does the image plus 2% spare fit? (yes/no)", "yes" if size * 1.02 <= free else "no")]


def _ex56():
    m0, m1, p = (bytes.fromhex(h.replace(" ", "")) for h in
                 ("2d 30 34 35 37 20 4e 47", "4e 20 31 38 2c 35 30 30", "2a 5e 53 20 29 25 4c 41"))
    miss = bytes(a ^ b ^ c for a, b, c in zip(m0, m1, p))
    row = 9_900_000 // 393_216
    return [num("1", "Usable volume capacity", 3 * 4_000_787_030_016, 0, "bytes"),
            num("2", "Row that holds volume offset 9,900,000", row),
            txt("3", "Recovered 8 bytes of the missing block, as ASCII", miss.decode()),
            mcq("4", "The contractor's weekend rebuild should be:",
                ["Approved", "Refused until examination of verified copies is complete"],
                "Refused until examination of verified copies is complete")]


CHECKS = {"1.3": _ex13, "1.5": _ex15, "1.8": _ex18, "2.1": _ex21, "2.4": _ex24, "2.5": _ex25, "2.7": _ex27,
          "3.2": _ex32, "3.3": _ex33, "3.6": _ex36, "5.2": _ex52, "5.6": _ex56}


def build(exercise_id):
    return CHECKS[exercise_id]()
