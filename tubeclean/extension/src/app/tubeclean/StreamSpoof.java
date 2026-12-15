package app.tubeclean;

import android.os.Looper;
import android.util.Log;

import com.google.protobuf.ExtensionRegistryLite;
import com.google.protos.youtube.api.innertube.StreamingDataOuterClass.StreamingData;

import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.ByteBuffer;
import java.nio.charset.Charset;
import java.util.Iterator;
import java.util.Locale;
import java.util.Map;
import java.util.concurrent.Callable;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.Future;
import java.util.concurrent.ThreadFactory;
import java.util.concurrent.TimeUnit;

/**
 * Replaces a track's StreamingData (its list of media URLs) with the one a
 * token-free client gets, so playback does not stall at ~1 minute.
 * Everything else in the player response stays the app's own.
 * Any failure returns the app's original StreamingData unchanged.
 */
public final class StreamSpoof {
    private static final String TAG = "tubeclean.spoof";
    private static final String ENDPOINT = "https://youtubei.googleapis.com/youtubei/v1/player?alt=proto&prettyPrint=false";
    private static final long OK_TTL_MS = 60L * 60 * 1000;   // stream URLs live ~6 h
    private static final long FAIL_TTL_MS = 2L * 60 * 1000;  // retry a failed track after 2 min
    private static final int MAX_CACHE = 64;
    private static final Charset UTF8 = Charset.forName("UTF-8");

    // StreamingData fields: 3 = adaptiveFormats (2 = url inside), 15 = serverAbrStreamingUrl.
    private static final int SD_FORMATS = 2, SD_ADAPTIVE = 3, SD_SABR_URL = 15, FMT_URL = 2;
    // PlayerResponse fields: 2 = playabilityStatus (1 = status, 0 = OK), 4 = streamingData.
    private static final int PR_PLAYABILITY = 2, PR_STREAMING = 4, PS_STATUS = 1;

    /** Clients whose media URLs work without a proof-of-origin token. Tried in order. */
    private static final String[][] CLIENTS = {
        // name, clientName, version, numeric id, user agent, extra client json
        {"ios_producer", "IOS_PRODUCER", "0.147.945", "92",
            "com.google.ios.youtubeproducer/0.147.945 (iPhone16,2; U; CPU iOS 18_3_2 like Mac OS X;)",
            "\"deviceMake\":\"Apple\",\"deviceModel\":\"iPhone16,2\",\"osName\":\"iPhone\",\"osVersion\":\"18.3.2.22D82\""},
        {"visionos", "VISIONOS", "1.02", "101",
            "Mozilla/5.0 (Macintosh; Intel Mac OS X 15_7_3) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/26.0 Safari/605.1.15",
            "\"deviceMake\":\"Apple\",\"deviceModel\":\"RealityDevice17,1\",\"osName\":\"visionOS\",\"osVersion\":\"26.5.23O471\""},
    };

    private static final class Entry {
        final long time = System.currentTimeMillis();
        final Future<byte[]> bytes;
        volatile StreamingData parsed;
        Entry(Future<byte[]> bytes) { this.bytes = bytes; }
    }

    private static final Map<String, Entry> CACHE = new ConcurrentHashMap<String, Entry>();
    private static final ExecutorService POOL = Executors.newCachedThreadPool(new ThreadFactory() {
        @Override public Thread newThread(Runnable r) {
            Thread t = new Thread(r, "tubeclean-spoof");
            t.setDaemon(true);
            return t;
        }
    });

    private StreamSpoof() {}

    /** Called from the app's streaming-model constructor. Never throws. */
    public static StreamingData streamingData(StreamingData original, String videoId) {
        try {
            if (videoId == null || videoId.length() != 11) return original;
            Entry e = entry(videoId);
            if (original != null && original == e.parsed) return original; // already ours (model copy)
            boolean main = Looper.myLooper() == Looper.getMainLooper();
            byte[] sd = e.bytes.get(main ? 2500 : 15000, TimeUnit.MILLISECONDS);
            if (sd == null) return original;
            StreamingData mine = e.parsed;
            if (mine == null) {
                mine = StreamingData.parseFrom(ByteBuffer.wrap(sd), ExtensionRegistryLite.getGeneratedRegistry());
                e.parsed = mine;
            }
            if (mine == null) return original;
            Log.i(TAG, "spoofed streams for " + videoId);
            return mine;
        } catch (Throwable t) {
            Log.w(TAG, "keeping original streams for " + videoId + ": " + t);
            return original;
        }
    }

    /** True for media URLs that came from a swapped-in client: fetch them as a plain GET. */
    public static boolean plainRequest(android.net.Uri uri) {
        try {
            String c = uri == null ? null : uri.getQueryParameter("c");
            if (c == null) return false;
            for (String[] client : CLIENTS) {
                if (client[1].equals(c)) return true;
            }
        } catch (Throwable ignored) {
        }
        return false;
    }

    private static final java.util.concurrent.atomic.AtomicInteger LOGGED = new java.util.concurrent.atomic.AtomicInteger();

    /** Diagnostics: what the player wanted to send for a swapped URL (first few only). */
    public static void logRequest(Object spec, int method, byte[] body, Map<?, ?> headers) {
        try {
            if (LOGGED.incrementAndGet() > 6) return;
            String uri = String.valueOf(spec);
            int q = uri.indexOf('?');
            StringBuilder names = new StringBuilder();
            if (q > 0) {
                for (String kv : uri.substring(q + 1).split("[&,]")) {
                    int eq = kv.indexOf('=');
                    String k = eq > 0 ? kv.substring(0, eq) : kv;
                    if (k.length() < 24) names.append(k).append(' ');
                }
            }
            Log.i(TAG, "request method=" + method + " body=" + (body == null ? -1 : body.length)
                + " headers=" + (headers == null ? "{}" : headers.keySet()) + " params=" + names);
        } catch (Throwable ignored) {
        }
    }

    private static Entry entry(final String videoId) {
        long now = System.currentTimeMillis();
        Entry e = CACHE.get(videoId);
        if (e != null) {
            boolean failed = e.bytes.isDone() && result(e) == null;
            if (now - e.time < (failed ? FAIL_TTL_MS : OK_TTL_MS)) return e;
            CACHE.remove(videoId, e);
        }
        if (CACHE.size() >= MAX_CACHE) {
            for (Iterator<Entry> it = CACHE.values().iterator(); it.hasNext(); ) {
                if (now - it.next().time > 5L * 60 * 1000) it.remove();
            }
            if (CACHE.size() >= MAX_CACHE) CACHE.clear();
        }
        Entry fresh = new Entry(POOL.submit(new Callable<byte[]>() {
            @Override public byte[] call() { return fetch(videoId); }
        }));
        Entry prev = ((ConcurrentHashMap<String, Entry>) CACHE).putIfAbsent(videoId, fresh);
        return prev != null ? prev : fresh;
    }

    private static byte[] result(Entry e) {
        try { return e.bytes.get(); } catch (Throwable t) { return null; }
    }

    static byte[] fetch(String videoId) {
        for (String[] c : CLIENTS) {
            try {
                byte[] sd = request(c, videoId);
                if (sd != null) {
                    Log.i(TAG, videoId + ": using " + c[0] + " streams");
                    return sd;
                }
            } catch (Throwable t) {
                Log.w(TAG, videoId + ": " + c[0] + " failed: " + t);
            }
        }
        Log.w(TAG, videoId + ": no token-free client worked, keeping the app's streams");
        return null;
    }

    private static byte[] request(String[] c, String videoId) throws Exception {
        Locale loc = Locale.getDefault();
        String hl = loc.getLanguage().isEmpty() ? "en" : loc.getLanguage();
        String gl = loc.getCountry().length() == 2 ? loc.getCountry() : "US";
        String body = "{\"context\":{\"client\":{\"clientName\":\"" + c[1] + "\",\"clientVersion\":\"" + c[2]
            + "\"," + c[5] + ",\"hl\":\"" + hl + "\",\"gl\":\"" + gl + "\"}},\"videoId\":\"" + videoId
            + "\",\"contentCheckOk\":true,\"racyCheckOk\":true}";
        HttpURLConnection con = (HttpURLConnection) new URL(ENDPOINT).openConnection();
        try {
            con.setConnectTimeout(6000);
            con.setReadTimeout(8000);
            con.setDoOutput(true);
            con.setRequestMethod("POST");
            con.setRequestProperty("Content-Type", "application/json");
            con.setRequestProperty("User-Agent", c[4]);
            con.setRequestProperty("X-YouTube-Client-Name", c[3]);
            con.setRequestProperty("X-YouTube-Client-Version", c[2]);
            OutputStream os = con.getOutputStream();
            os.write(body.getBytes(UTF8));
            os.close();
            if (con.getResponseCode() != 200) {
                Log.w(TAG, videoId + ": " + c[0] + " HTTP " + con.getResponseCode());
                return null;
            }
            InputStream in = con.getInputStream();
            ByteArrayOutputStream buf = new ByteArrayOutputStream(1 << 16);
            byte[] chunk = new byte[16384];
            for (int n; (n = in.read(chunk)) > 0; ) buf.write(chunk, 0, n);
            in.close();
            return streamingDataOf(buf.toByteArray(), videoId, c[0]);
        } finally {
            con.disconnect();
        }
    }

    /** Pulls streamingData out of a PlayerResponse, checks it is usable, drops the SABR URL. */
    static byte[] streamingDataOf(byte[] pr, String videoId, String client) {
        byte[] ps = Proto.first(pr, PR_PLAYABILITY);
        long status = ps == null ? -1 : Proto.firstVarint(ps, PS_STATUS, 0);
        if (status != 0) {
            Log.w(TAG, videoId + ": " + client + " playability status " + status);
            return null;
        }
        byte[] sd = Proto.first(pr, PR_STREAMING);
        if (sd == null) return null;
        boolean hasUrl = false;
        for (byte[] f : Proto.all(sd, SD_ADAPTIVE)) {
            if (Proto.first(f, FMT_URL) != null) { hasUrl = true; break; }
        }
        if (!hasUrl) {
            for (byte[] f : Proto.all(sd, SD_FORMATS)) {
                if (Proto.first(f, FMT_URL) != null) { hasUrl = true; break; }
            }
        }
        if (!hasUrl) {
            Log.w(TAG, videoId + ": " + client + " returned no direct URLs");
            return null;
        }
        // The SABR URL would make the player use server-driven streaming, which needs the token again.
        return Proto.without(sd, SD_SABR_URL);
    }
}
