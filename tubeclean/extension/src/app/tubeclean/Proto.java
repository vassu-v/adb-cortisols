package app.tubeclean;

import java.io.ByteArrayOutputStream;
import java.util.ArrayList;
import java.util.List;

/** Minimal protobuf wire-format reader: enough to pick fields out of a message. */
final class Proto {
    private Proto() {}

    private static final class Reader {
        final byte[] b;
        int i;
        Reader(byte[] b) { this.b = b; }

        long varint() {
            long r = 0;
            for (int s = 0; s < 64; s += 7) {
                int c = b[i++] & 0xff;
                r |= (long) (c & 0x7f) << s;
                if (c < 0x80) return r;
            }
            throw new IllegalArgumentException("bad varint");
        }

        /** Skips the value of a field with the given wire type; returns [start, end) of its payload. */
        int[] skip(int type) {
            switch (type) {
                case 0: { int s = i; varint(); return new int[] {s, i}; }
                case 1: { int s = i; i += 8; return new int[] {s, i}; }
                case 5: { int s = i; i += 4; return new int[] {s, i}; }
                case 2: {
                    long n = varint();
                    if (n < 0 || n > b.length - i) throw new IllegalArgumentException("bad length");
                    int s = i; i += (int) n; return new int[] {s, i};
                }
                default: throw new IllegalArgumentException("wire type " + type);
            }
        }
    }

    static byte[] first(byte[] msg, int field) {
        List<byte[]> l = collect(msg, field, true);
        return l.isEmpty() ? null : l.get(0);
    }

    static List<byte[]> all(byte[] msg, int field) {
        return collect(msg, field, false);
    }

    private static List<byte[]> collect(byte[] msg, int field, boolean one) {
        List<byte[]> out = new ArrayList<byte[]>();
        Reader r = new Reader(msg);
        while (r.i < msg.length) {
            long key = r.varint();
            int type = (int) (key & 7);
            int[] span = r.skip(type);
            if ((key >>> 3) == field && type == 2) {
                byte[] v = new byte[span[1] - span[0]];
                System.arraycopy(msg, span[0], v, 0, v.length);
                out.add(v);
                if (one) break;
            }
        }
        return out;
    }

    static long firstVarint(byte[] msg, int field, long dflt) {
        Reader r = new Reader(msg);
        while (r.i < msg.length) {
            long key = r.varint();
            int type = (int) (key & 7);
            if ((key >>> 3) == field && type == 0) return r.varint();
            r.skip(type);
        }
        return dflt;
    }

    /** Copy of msg with every occurrence of a top-level field removed. */
    static byte[] without(byte[] msg, int field) {
        ByteArrayOutputStream out = new ByteArrayOutputStream(msg.length);
        Reader r = new Reader(msg);
        while (r.i < msg.length) {
            int start = r.i;
            long key = r.varint();
            r.skip((int) (key & 7));
            if ((key >>> 3) != field) out.write(msg, start, r.i - start);
        }
        return out.toByteArray();
    }
}
