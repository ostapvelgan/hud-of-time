"""Offline check for a runtime call-site patch: inside one lifted function's machine code (its .pdata extent), list the
direct calls (E8 rel32) and jumps (E9 rel32) to a given callee, with the x30 return address the lifted code stores
just before each call. Reads the exe only.

usage: scan_callsites.py <exe> <caller_rva hex> <callee_rva hex>
"""
import struct
import sys


def main():
    exe, caller, callee = sys.argv[1], int(sys.argv[2], 16), int(sys.argv[3], 16)
    with open(exe, "rb") as f:
        head = f.read(0x1000)
        pe = struct.unpack_from("<I", head, 0x3C)[0]
        nsec = struct.unpack_from("<H", head, pe + 6)[0]
        optsz = struct.unpack_from("<H", head, pe + 20)[0]
        opt = pe + 24
        exc_rva, exc_size = struct.unpack_from("<II", head, opt + 112 + 3 * 8)   # data directory 3: exception
        secs = []
        for i in range(nsec):
            o = opt + optsz + 40 * i
            name = head[o:o + 8].rstrip(b"\0").decode()
            vsize, va, rsize, raw = struct.unpack_from("<IIII", head, o + 8)
            secs.append((name, va, max(vsize, rsize), raw))

        def read(rva, n):
            for name, va, size, raw in secs:
                if va <= rva < va + size:
                    f.seek(raw + rva - va)
                    return f.read(n)
            raise SystemExit("rva %x not in a section" % rva)

        pdata = read(exc_rva, exc_size)
        begin = end = None
        lo, hi = 0, exc_size // 12 - 1
        while lo <= hi:                       # RUNTIME_FUNCTION entries are sorted by BeginAddress
            mid = (lo + hi) // 2
            b, e, _ = struct.unpack_from("<III", pdata, mid * 12)
            if caller < b:
                hi = mid - 1
            elif caller >= e:
                lo = mid + 1
            else:
                begin, end = b, e
                break
        if begin is None:
            raise SystemExit("no .pdata entry for %x" % caller)
        code = read(begin, end - begin)
        print("caller %x: .pdata extent %x..%x (%d bytes)%s" % (caller, begin, end, end - begin,
              "" if begin == caller else "  (NOTE: entry starts before the symbol)"))
        hits = []
        for i in range(len(code) - 4):
            op = code[i]
            if op not in (0xE8, 0xE9):
                continue
            rel = struct.unpack_from("<i", code, i + 1)[0]
            if begin + i + 5 + rel == callee:
                # the stored return address: look back for an imm32 equal to a plausible guest address
                back = code[max(0, i - 48):i]
                ret = [struct.unpack_from("<I", back, j)[0] for j in range(len(back) - 3)]
                ret = [r for r in ret if 0x80020000 <= r < 0x90000000]
                hits.append((begin + i, "call" if op == 0xE8 else "jmp ", ret[-1] if ret else None, code[max(0, i - 24):i + 5].hex()))
        for rva, kind, ret, ctx in hits:
            print("  %s at rva %x  stored x30 %s   bytes ..%s" % (kind, rva, "%x" % ret if ret else "?", ctx))
        print("%d site(s)" % len(hits))


if __name__ == "__main__":
    main()
