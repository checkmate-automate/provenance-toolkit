"""Run with isolated Python in a temporary directory containing only this and cofactor.py."""
import hashlib
import json
import sys

PIN = "2e622e5e788cc6deba4a70000f29b9ce134fb0959b119c1cf793b2ca0ae8628d"


def predict(inputs, project):
    if hashlib.sha256(json.dumps(inputs, sort_keys=True).encode()).hexdigest() != PIN:
        raise ValueError("The input-only archive fixture has changed")
    outputs = {}
    for source in inputs:
        row = source.copy()
        name = row["name"]
        prime = "p" in row
        bits = int(row["p"], 16).bit_length() if prime else int(row["m"])
        width = 2 * ((bits + 7) // 8)

        def expand(role, printed=False):
            value = 0
            for i in range((bits + 159) // 160):
                key = "seedE" if printed and i else "seed" + role
                msg = ((int(row[key], 16) + i) % (1 << 160)).to_bytes(20, "big")
                value = (value << 160) | int.from_bytes(hashlib.sha1(msg).digest(), "big")
            return value & ((1 << (bits - int(prime))) - 1)

        predictions = outputs[name] = {}

        def emit(key, value, literal=None):
            predictions[key] = {"paper":f"{value:0{width}x}",
                                "printed":f"{value if literal is None else literal:0{width}x}"}

        if row["seedE"] == "NO":
            row["b"] = "01"  # Koblitz definition, not a prediction
        else:
            key = "r" if prime else "b"
            emit(key, expand("E"))
            row[key] = predictions[key]["paper"]
        for role, raw in (("P", "U"), ("Q", "V")):
            x = expand(role)
            if prime:
                emit(role + "_x", x, expand(role, printed=True))
            else:
                emit(raw + "_x", x)
                final_x, final_y = project(row, raw, x)
                emit(role + "_x", final_x)
                emit(role + "_y", final_y)
    return outputs


if __name__ == "__main__":
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).parent))
    from cofactor import project

    def deny_files(event, args):
        if event == "open":
            raise PermissionError("File access disabled during prediction")

    sys.addaudithook(deny_files)
    print(json.dumps(predict(json.loads(sys.stdin.read()), project), sort_keys=True))
