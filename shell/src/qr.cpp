#include "qr.h"

#include <QList>

namespace qr {

static uchar gfMul(uchar a, uchar b)
{
    int r = 0, x = a;
    for (int i = 0; i < 8; ++i) {
        if (b & (1 << i))
            r ^= x;
        x <<= 1;
        if (x & 0x100)
            x ^= 0x11d;
    }
    return uchar(r);
}

QByteArray reedSolomon(const QByteArray &data, int ec)
{
    QByteArray gen(ec, 0); // generator coefficients, leading 1 omitted
    gen[ec - 1] = 1;
    uchar root = 1;
    for (int i = 0; i < ec; ++i) {
        for (int j = 0; j < ec; ++j) {
            gen[j] = char(gfMul(uchar(gen[j]), root));
            if (j + 1 < ec)
                gen[j] = char(gen[j] ^ gen[j + 1]);
        }
        root = gfMul(root, 2);
    }
    QByteArray rem(ec, 0);
    for (char d : data) {
        const uchar factor = uchar(d ^ rem[0]);
        rem.remove(0, 1);
        rem.append(char(0));
        for (int j = 0; j < ec; ++j)
            rem[j] = char(rem[j] ^ gfMul(uchar(gen[j]), factor));
    }
    return rem;
}

QStringList encode(const QByteArray &text)
{
    static const int dataLen[] = {19, 34, 55, 80, 108};
    static const int ecLen[] = {7, 10, 15, 20, 26};
    int version = 0;
    for (int v = 1; v <= 5; ++v)
        if (text.size() <= dataLen[v - 1] - 2) {
            version = v;
            break;
        }
    if (text.isEmpty() || !version)
        return {};

    QList<int> bits;
    auto put = [&bits](int value, int count) {
        for (int i = count - 1; i >= 0; --i)
            bits << ((value >> i) & 1);
    };
    const int capacity = dataLen[version - 1] * 8;
    put(4, 4);
    put(int(text.size()), 8);
    for (char c : text)
        put(uchar(c), 8);
    for (int i = 0; i < 4 && bits.size() < capacity; ++i)
        bits << 0;
    while (bits.size() % 8)
        bits << 0;
    for (int pad = 0xEC; bits.size() < capacity; pad ^= 0xEC ^ 0x11)
        put(pad, 8);
    QByteArray data(capacity / 8, 0);
    for (int i = 0; i < capacity; ++i)
        data[i / 8] = char(data[i / 8] | (bits[i] << (7 - i % 8)));
    const QByteArray all = data + reedSolomon(data, ecLen[version - 1]);

    const int n = 17 + 4 * version;
    QList<QByteArray> m(n, QByteArray(n, 0)), fixed(n, QByteArray(n, 0));
    auto set = [&](int x, int y, bool dark) {
        m[y][x] = dark;
        fixed[y][x] = 1;
    };
    for (int i = 0; i < n; ++i) { // timing patterns
        set(6, i, i % 2 == 0);
        set(i, 6, i % 2 == 0);
    }
    auto finder = [&](int cx, int cy) {
        for (int dy = -4; dy <= 4; ++dy)
            for (int dx = -4; dx <= 4; ++dx) {
                const int x = cx + dx, y = cy + dy, d = qMax(qAbs(dx), qAbs(dy));
                if (x >= 0 && x < n && y >= 0 && y < n)
                    set(x, y, d != 2 && d != 4);
            }
    };
    finder(3, 3);
    finder(n - 4, 3);
    finder(3, n - 4);
    if (version >= 2) // single alignment pattern
        for (int dy = -2; dy <= 2; ++dy)
            for (int dx = -2; dx <= 2; ++dx)
                set(n - 7 + dx, n - 7 + dy, qMax(qAbs(dx), qAbs(dy)) != 1);

    // format information: level L (01) with mask 0, BCH(15,5)
    const int value = 1 << 3;
    int rem = value;
    for (int i = 0; i < 10; ++i)
        rem = (rem << 1) ^ ((rem >> 9) * 0x537);
    const int format = ((value << 10) | rem) ^ 0x5412;
    auto bit = [format](int i) { return bool((format >> i) & 1); };
    for (int i = 0; i <= 5; ++i)
        set(8, i, bit(i));
    set(8, 7, bit(6));
    set(8, 8, bit(7));
    set(7, 8, bit(8));
    for (int i = 9; i < 15; ++i)
        set(14 - i, 8, bit(i));
    for (int i = 0; i < 8; ++i)
        set(n - 1 - i, 8, bit(i));
    for (int i = 8; i < 15; ++i)
        set(8, n - 15 + i, bit(i));
    set(8, n - 8, true);

    int index = 0;
    bool up = true;
    for (int right = n - 1; right >= 1; right -= 2) {
        if (right == 6)
            right = 5;
        for (int i = 0; i < n; ++i) {
            const int y = up ? n - 1 - i : i;
            for (int x : {right, right - 1}) {
                if (fixed[y][x])
                    continue;
                bool dark = false;
                if (index < all.size() * 8)
                    dark = (uchar(all[index / 8]) >> (7 - index % 8)) & 1;
                ++index;
                m[y][x] = dark != ((x + y) % 2 == 0);
            }
        }
        up = !up;
    }

    QStringList rows;
    for (const auto &row : std::as_const(m)) {
        QString s;
        for (char c : row)
            s += c ? QLatin1Char('1') : QLatin1Char('0');
        rows << s;
    }
    return rows;
}

} // namespace qr
