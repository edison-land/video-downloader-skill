# ==============================================================================
# 微信视频号视频解密 —— 纯 Python 实现（无需浏览器 / Node / WASM）
# WeChat Channels video decryption — pure Python (no browser / Node / WASM)
#
# 视频号视频仅加密文件前 131072 字节(128KB)，使用 Isaac64 PRNG 生成的密钥流做 XOR。
# 算法经真实样本（decode_key + 加密视频）端到端验证：解密结果为合法可播放 MP4。
#
# WeChat Channels only encrypts the first 131072 bytes (128KB) of the file, XOR-ing
# them with a keystream produced by the Isaac64 PRNG. The algorithm has been verified
# end-to-end against a real sample (decode_key + encrypted video): the decrypted
# output is a valid, playable MP4.
#
# 关键约定 / Key conventions:
#   - Isaac64 以 rsl[0] = decode_key（其余为 0）作为种子，标准 randinit(flag=True)
#   - 输出按 rand() 消费顺序（每批 256 个 uint64 逆序）取值
#   - 每个 uint64 以 big-endian 序列化为 8 字节
# ==============================================================================

MASK = (1 << 64) - 1
KEYSTREAM_SIZE = 131072  # 加密作用的字节数 / number of encrypted bytes


def _u64(x):
    return x & MASK


class Isaac64:
    """Isaac64 伪随机数生成器 / Isaac64 PRNG."""

    def __init__(self, seed_rsl, flag=True):
        self.mm = [0] * 256
        self.rsl = (list(seed_rsl) + [0] * 256)[:256]
        self.aa = self.bb = self.cc = 0
        self.randcnt = 0
        self._randinit(flag)

    @staticmethod
    def _mix(a, b, c, d, e, f, g, h):
        a = _u64(a - e); f ^= (h >> 9);        h = _u64(h + a)
        b = _u64(b - f); g ^= _u64(a << 9);    a = _u64(a + b)
        c = _u64(c - g); h ^= (b >> 23);       b = _u64(b + c)
        d = _u64(d - h); a ^= _u64(c << 15);   c = _u64(c + d)
        e = _u64(e - a); b ^= (d >> 14);       d = _u64(d + e)
        f = _u64(f - b); c ^= _u64(e << 20);   e = _u64(e + f)
        g = _u64(g - c); d ^= (f >> 17);       f = _u64(f + g)
        h = _u64(h - d); e ^= _u64(g << 14);   g = _u64(g + h)
        return a, b, c, d, e, f, g, h

    def _randinit(self, flag):
        val = 0x9e3779b97f4a7c13  # golden ratio
        a = b = c = d = e = f = g = h = val
        for _ in range(4):
            a, b, c, d, e, f, g, h = self._mix(a, b, c, d, e, f, g, h)
        for i in range(0, 256, 8):
            if flag:
                a = _u64(a + self.rsl[i]);     b = _u64(b + self.rsl[i + 1])
                c = _u64(c + self.rsl[i + 2]); d = _u64(d + self.rsl[i + 3])
                e = _u64(e + self.rsl[i + 4]); f = _u64(f + self.rsl[i + 5])
                g = _u64(g + self.rsl[i + 6]); h = _u64(h + self.rsl[i + 7])
            a, b, c, d, e, f, g, h = self._mix(a, b, c, d, e, f, g, h)
            self.mm[i:i + 8] = [a, b, c, d, e, f, g, h]
        if flag:
            for i in range(0, 256, 8):
                a = _u64(a + self.mm[i]);     b = _u64(b + self.mm[i + 1])
                c = _u64(c + self.mm[i + 2]); d = _u64(d + self.mm[i + 3])
                e = _u64(e + self.mm[i + 4]); f = _u64(f + self.mm[i + 5])
                g = _u64(g + self.mm[i + 6]); h = _u64(h + self.mm[i + 7])
                a, b, c, d, e, f, g, h = self._mix(a, b, c, d, e, f, g, h)
                self.mm[i:i + 8] = [a, b, c, d, e, f, g, h]
        self._isaac()
        self.randcnt = 256

    def _isaac(self):
        mm = self.mm
        a = self.aa
        self.cc = _u64(self.cc + 1)
        b = _u64(self.bb + self.cc)
        r = [0] * 256

        def ind(x):
            return mm[(x >> 3) & 255]

        def step(mix, a, b, i, i2):
            x = mm[i]
            a = _u64(mix + mm[i2])
            y = _u64(ind(x) + a + b)
            mm[i] = y
            b = _u64(ind(y >> 8) + x)
            r[i] = b
            return a, b

        for i in range(128):
            i2 = i + 128
            s = i & 3
            mix = (_u64(~(a ^ _u64(a << 21))) if s == 0 else
                   _u64(a ^ (a >> 5)) if s == 1 else
                   _u64(a ^ _u64(a << 12)) if s == 2 else
                   _u64(a ^ (a >> 33)))
            a, b = step(mix, a, b, i, i2)
        for i in range(128, 256):
            i2 = i - 128
            s = i & 3
            mix = (_u64(~(a ^ _u64(a << 21))) if s == 0 else
                   _u64(a ^ (a >> 5)) if s == 1 else
                   _u64(a ^ _u64(a << 12)) if s == 2 else
                   _u64(a ^ (a >> 33)))
            a, b = step(mix, a, b, i, i2)
        self.aa = a
        self.bb = b
        self.rsl = r
        return r


def generate_keystream(decode_key, n=KEYSTREAM_SIZE):
    """根据 decode_key 生成 n 字节密钥流 / Generate an n-byte keystream from decode_key."""
    rng = Isaac64([int(decode_key)] + [0] * 255, True)
    out = bytearray()
    batch = rng.rsl
    while len(out) < n:
        for v in reversed(batch):            # rand() 消费顺序 / rand() consumption order
            out += int(v).to_bytes(8, "big")  # big-endian
        if len(out) < n:
            batch = rng._isaac()
    return bytes(out[:n])


def decrypt_video(data, decode_key):
    """
    解密视频号视频字节。仅前 131072 字节被加密，其余原样保留。
    Decrypt WeChat Channels video bytes. Only the first 131072 bytes are encrypted.

    :param data: 加密视频完整字节 / full encrypted video bytes
    :param decode_key: TikHub 返回的 media.decode_key
    :return: 解密后的视频字节 / decrypted video bytes
    """
    n = min(KEYSTREAM_SIZE, len(data))
    ks = generate_keystream(decode_key, n)
    out = bytearray(data)
    for i in range(n):
        out[i] ^= ks[i]
    return bytes(out)
