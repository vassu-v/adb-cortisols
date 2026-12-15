package app.tubeclean;

import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.Charset;

/**
 * CI-only check, not shipped in the APK. Run on the emulator with app_process:
 * fetches a track's streams the way the patched app does, then downloads a chunk
 * ~2 minutes into the audio, which is where unspoofed playback stalls.
 * Exit 0 = works, 1 = code/stream problem, 2 = no client answered (network / bot check).
 */
public final class SelfTest {
    private static final String MUSIC_UA =
        "com.google.android.apps.youtube.music/9.50.51 (Linux; U; Android 14) gzip";

    public static void main(String[] args) throws Exception {
        String vid = args.length > 0 ? args[0] : "dQw4w9WgXcQ";
        byte[] sd = StreamSpoof.fetch(vid);
        if (sd == null) {
            System.out.println("SELFTEST " + vid + " NO-CLIENT");
            System.exit(2);
        }
        if (Proto.first(sd, 15) != null) {
            System.out.println("SELFTEST " + vid + " FAIL sabr url still present");
            System.exit(1);
        }
        Charset utf8 = Charset.forName("UTF-8");
        String url = null;
        int formats = 0;
        for (byte[] f : Proto.all(sd, 3)) {
            formats++;
            byte[] mime = Proto.first(f, 5), u = Proto.first(f, 2);
            if (url == null && mime != null && u != null && new String(mime, utf8).startsWith("audio/")) {
                url = new String(u, utf8);
            }
        }
        if (url == null) {
            System.out.println("SELFTEST " + vid + " FAIL no audio url among " + formats + " formats");
            System.exit(1);
        }
        HttpURLConnection con = (HttpURLConnection) new URL(url + "&range=2000000-2065535").openConnection();
        con.setRequestProperty("User-Agent", MUSIC_UA);
        con.setConnectTimeout(10000);
        con.setReadTimeout(10000);
        int code = con.getResponseCode();
        con.disconnect();
        System.out.println("SELFTEST " + vid + " formats=" + formats + " range@2min=HTTP " + code);
        System.exit(code == 200 || code == 206 ? 0 : 1);
    }
}
