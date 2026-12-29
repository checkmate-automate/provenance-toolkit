"""Forward cofactor step for the fixed public binary Challenge examples."""


def project(row, raw, x):
    name = row["name"]
    m = int(row["m"])
    modulus = 1
    for term in row["f"].split("+"):
        if term.startswith("x"):
            modulus |= 1 << int(term[1:] or 1)
    if modulus.bit_length() != m + 1:
        raise ValueError(name)
    a, b, h = (int(row[k], 16) for k in ("a", "b", "h"))

    def mul(x, y):
        out = 0
        while y:
            if y & 1:
                out ^= x
            y >>= 1
            x <<= 1
            if x >> m:
                x ^= modulus
        return out

    def divide(x, y):
        u, v, r, s = y, modulus, 1, 0
        while u != 1:
            if not u:
                raise ValueError("Noninvertible denominator")
            if u < v:
                u, v, r, s = v, u, s, r
            shift = u.bit_length() - v.bit_length()
            u ^= v << shift
            r ^= s << shift
        return mul(x, r)

    def valid(x, y):
        return (max(x, y).bit_length() <= m and
                mul(y, y ^ x) == mul(mul(x, x), x ^ a) ^ b)

    def double(point):
        x, y = point
        slope = x ^ divide(y, x)
        z = mul(slope, slope ^ 1) ^ a
        return z, mul(x, x) ^ mul(slope ^ 1, z)

    def add(left, right):
        x, y = left
        u, v = right
        slope = divide(y ^ v, x ^ u)
        z = mul(slope, slope ^ 1) ^ x ^ u ^ a
        return z, mul(slope, x ^ z) ^ z ^ y

    start = x, int(row[raw + "_y"], 16)
    if not valid(*start):
        raise ValueError(f"{name} {raw} failed input validation")
    result = double(start)
    if h in (4, 76):
        result = double(result)
    if h == 76:
        # ECC2-353 uses hexadecimal 4C. 76 = 64 + 8 + 4.
        eight = double(result)
        sixty_four = double(double(double(eight)))
        result = add(sixty_four, add(eight, result))
    if h not in (2, 4, 76) or not valid(*result):
        raise ValueError(f"{name} invalid cofactor or result")
    return result
