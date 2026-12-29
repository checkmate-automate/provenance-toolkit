"""OpenSSL checks for the pinned Certicom archive only."""
import ctypes as c
from ctypes.util import find_library
from contextlib import ExitStack
from pathlib import Path
import sys


def library():
    if sys.platform == "win32":
        folder = Path(sys.base_prefix) / "DLLs"
        path = next((str(folder / f) for f in ("libcrypto-3.dll", "libcrypto-3-x64.dll")
                     if (folder / f).is_file()), None)
    else:
        path = find_library("crypto")
    if not path:
        raise RuntimeError("OpenSSL libcrypto is required")
    lib = c.CDLL(path)
    ptr, num = c.c_void_p, c.c_int
    signatures = {
        "BN_CTX_new": (ptr,), "BN_CTX_free": (None, ptr),
        "BN_bin2bn": (ptr, c.c_char_p, num, ptr), "BN_free": (None, ptr),
        "EC_GROUP_new_curve_GF2m": (ptr, ptr, ptr, ptr, ptr),
        "EC_GROUP_new_curve_GFp": (ptr, ptr, ptr, ptr, ptr),
        "EC_GROUP_free": (None, ptr), "EC_POINT_new": (ptr, ptr),
        "EC_POINT_free": (None, ptr),
        "EC_POINT_set_affine_coordinates": (num, ptr, ptr, ptr, ptr, ptr),
        "EC_POINT_is_on_curve": (num, ptr, ptr, ptr),
        "EC_POINT_mul": (num, ptr, ptr, ptr, ptr, ptr, ptr),
        "EC_POINT_point2oct": (c.c_size_t, ptr, ptr, num, ptr, c.c_size_t, ptr),
    }
    for name, (result, *args) in signatures.items():
        fn = getattr(lib, name)
        fn.restype, fn.argtypes = result, args
    return lib


def public_checks(lib, row):
    """Compare public fixture points with OpenSSL's uncompressed encoding."""
    with ExitStack() as stack:
        def own(handle, release):
            if not handle:
                raise ValueError("OpenSSL initialization failed for " + row["name"])
            stack.callback(release, handle)
            return handle

        def bn(value):
            data = bytes.fromhex(value.zfill(len(value) + len(value) % 2))
            return own(lib.BN_bin2bn(data, len(data), None), lib.BN_free)

        ctx = own(lib.BN_CTX_new(), lib.BN_CTX_free)
        if "p" in row:
            field = row["p"]
            create = lib.EC_GROUP_new_curve_GFp
            bits = int(field, 16).bit_length()
        else:
            bits = int(row["m"])
            poly = 1
            for term in row["f"].split("+"):
                if term.startswith("x"):
                    poly |= 1 << int(term[1:] or 1)
            field = f"{poly:x}"
            create = lib.EC_GROUP_new_curve_GF2m
        group = own(create(bn(field), bn(row["a"]), bn(row["b"]), ctx), lib.EC_GROUP_free)
        width = (bits + 7) // 8
        out = own(lib.EC_POINT_new(group), lib.EC_POINT_free)

        def encoded(point, factor):
            if lib.EC_POINT_mul(group, out, None, point, bn(factor), ctx) != 1:
                raise ValueError("OpenSSL multiplication failed")
            buf = c.create_string_buffer(1 + 2 * width)
            length = lib.EC_POINT_point2oct(group, out, 4, buf, len(buf), ctx)
            if not length:
                raise ValueError("OpenSSL encoding failed")
            return buf.raw[:length].hex()

        results = []
        for label in "PQ":
            point = own(lib.EC_POINT_new(group), lib.EC_POINT_free)
            x, y = (bn(row[label + "_" + axis]) for axis in "xy")
            if (lib.EC_POINT_set_affine_coordinates(group, point, x, y, ctx) != 1
                    or lib.EC_POINT_is_on_curve(group, point, ctx) != 1):
                raise ValueError(f"{row['name']} {label} failed point validation")
            results.append(("Published n", label, "00", encoded(point, row["n"]),
                            "On curve. Infinity encoded as 00"))
            if label == "P" and "answer" in row:
                target = "04" + "".join(row["Q_" + k].lower().zfill(2*width) for k in "xy")
                results.append(("Published answer", "Q", target, encoded(point, row["answer"]),
                                "Section 6.1, " + row["date"]))
        return results
