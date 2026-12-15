package com.beet.firestickremote;

import java.io.ByteArrayOutputStream;
import java.io.DataInputStream;
import java.io.IOException;
import java.io.OutputStream;
import java.net.Inet4Address;
import java.net.InetAddress;
import java.net.InetSocketAddress;
import java.net.NetworkInterface;
import java.net.Socket;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.nio.charset.StandardCharsets;
import java.text.Normalizer;
import java.util.ArrayList;
import java.util.Collections;
import java.util.Enumeration;
import java.util.HashMap;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;
import java.util.concurrent.Callable;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.Future;
import java.util.concurrent.atomic.AtomicInteger;

/**
 * Cliente ADB-over-TCP puro em Java para controlar o Amazon Fire TV Stick direto pela rede Wi-Fi.
 */
public final class AdbClient {
    public static final int DEFAULT_PORT = 5555;

    private static final int CMD_CNXN = 0x4e584e43;
    private static final int CMD_AUTH = 0x48545541;
    private static final int CMD_OPEN = 0x4e45504f;
    private static final int CMD_OKAY = 0x59414b4f;
    private static final int CMD_CLSE = 0x45534c43;
    private static final int CMD_WRTE = 0x45545257;

    private static final int ADB_VERSION = 0x01000000;
    private static final int ADB_MAXDATA = 256 * 1024;
    private static final int AUTH_TOKEN = 1;
    private static final int AUTH_SIGNATURE = 2;
    private static final int AUTH_RSAPUBLICKEY = 3;

    public static final class AppDef {
        public final String id;
        public final String label;
        public final int colorHex;
        public final String[] packages;
        public final String[] keywords;

        public AppDef(String id, String label, int colorHex, String[] packages, String[] keywords) {
            this.id = id;
            this.label = label;
            this.colorHex = colorHex;
            this.packages = packages;
            this.keywords = keywords;
        }
    }

    public static final AppDef[] DEFAULT_APPS = new AppDef[] {
        new AppDef(
            "prime",
            "Prime Video",
            0xFF00A8E1,
            new String[] { "com.amazon.avod", "com.amazon.firebat", "com.amazon.avod.thirdpartyclient" },
            new String[] { "avod", "firebat", "primevideo" }
        ),
        new AppDef(
            "youtube",
            "YouTube",
            0xFFD90429,
            new String[] { "com.amazon.firetv.youtube", "com.google.android.youtube.tv", "com.teamsmart.videomanager.tv" },
            new String[] { "youtube", "smarttube" }
        ),
        new AppDef(
            "disney",
            "Disney+",
            0xFF113CCF,
            new String[] { "com.disney.disneyplus" },
            new String[] { "disney" }
        ),
        new AppDef(
            "globoplay",
            "Globoplay",
            0xFFE10531,
            new String[] { "com.globo.globotv", "com.globo.globoplay" },
            new String[] { "globo" }
        ),
        new AppDef(
            "skyplus",
            "Sky+",
            0xFFB80025,
            new String[] { "br.com.skymais", "com.sky.skyplus", "com.directv.dgo", "com.dtv.dgo" },
            new String[] { "skymais", "skyplus", "sky", "dgo" }
        )
    };

    private static final Map<String, Integer> KEYCODES = buildKeycodes();

    private static Map<String, Integer> buildKeycodes() {
        Map<String, Integer> m = new HashMap<String, Integer>();
        m.put("up", 19);
        m.put("down", 20);
        m.put("left", 21);
        m.put("right", 22);
        m.put("ok", 23);
        m.put("select", 23);
        m.put("back", 4);
        m.put("home", 3);
        m.put("menu", 82);
        m.put("play_pause", 85);
        m.put("rewind", 89);
        m.put("fast_forward", 90);
        m.put("prev", 88);
        m.put("next", 87);
        m.put("stop", 86);
        m.put("vol_up", 24);
        m.put("vol_down", 25);
        m.put("mute", 164);
        m.put("power", 26);
        m.put("sleep", 223);
        m.put("wake", 224);
        m.put("search", 84);
        m.put("del", 67);
        m.put("enter", 66);
        return Collections.unmodifiableMap(m);
    }

    private static final class AdbPacket {
        final int cmd;
        final int arg0;
        final int arg1;
        final byte[] data;

        AdbPacket(int cmd, int arg0, int arg1, byte[] data) {
            this.cmd = cmd;
            this.arg0 = arg0;
            this.arg1 = arg1;
            this.data = data;
        }
    }

    private final AdbCrypto crypto;
    private final Object lock = new Object();
    private final AtomicInteger nextStreamId = new AtomicInteger(1);

    private Socket socket;
    private DataInputStream in;
    private OutputStream out;
    private String connectedIp = "";
    private int connectedPort = DEFAULT_PORT;
    private String banner = "";
    private int shellLocalId = 0;
    private int shellRemoteId = 0;
    private List<String> packagesCache = null;

    public AdbClient(AdbCrypto crypto) {
        this.crypto = crypto;
    }

    public boolean isConnected() {
        synchronized (lock) {
            return socket != null && socket.isConnected() && !socket.isClosed();
        }
    }

    public String getConnectedIp() {
        synchronized (lock) {
            return connectedIp;
        }
    }

    public String getDeviceSummary() {
        synchronized (lock) {
            if (!isConnected()) {
                return "";
            }
            if (banner != null && !banner.isEmpty()) {
                return banner;
            }
            return connectedIp + ":" + connectedPort;
        }
    }

    public void disconnect() {
        synchronized (lock) {
            closeLocked();
        }
    }

    private void closeLocked() {
        shellLocalId = 0;
        shellRemoteId = 0;
        banner = "";
        if (socket != null) {
            try {
                socket.close();
            } catch (IOException ignored) {
            }
        }
        socket = null;
        in = null;
        out = null;
    }

    public String connect(String ip, int port) throws Exception {
        String cleanIp = validateHost(ip);
        if (port < 1 || port > 65535) {
            throw new IllegalArgumentException("Porta invalida.");
        }

        synchronized (lock) {
            closeLocked();
            packagesCache = null;

            Socket sock = new Socket();
            sock.setTcpNoDelay(true);
            sock.connect(new InetSocketAddress(cleanIp, port), 3500);
            sock.setSoTimeout(15000);

            this.socket = sock;
            this.in = new DataInputStream(sock.getInputStream());
            this.out = sock.getOutputStream();
            this.connectedIp = cleanIp;
            this.connectedPort = port;

            try {
                sendPacketLocked(CMD_CNXN, ADB_VERSION, ADB_MAXDATA, "host::\0".getBytes(StandardCharsets.UTF_8));
                boolean sentPublicKey = false;

                while (true) {
                    AdbPacket pkt = readPacketLocked();
                    if (pkt.cmd == CMD_CNXN) {
                        this.banner = parseDeviceBanner(pkt.data);
                        sock.setSoTimeout(7000);
                        return this.banner;
                    }
                    if (pkt.cmd == CMD_AUTH) {
                        if (pkt.arg0 != AUTH_TOKEN) {
                            throw new IOException("Handshake ADB inesperado (AUTH " + pkt.arg0 + ").");
                        }
                        if (!sentPublicKey) {
                            byte[] sig = crypto.signToken(pkt.data);
                            sendPacketLocked(CMD_AUTH, AUTH_SIGNATURE, 0, sig);
                            sentPublicKey = true;
                        } else {
                            // TV ainda nao autorizou esta chave: envia chave publica e aguarda usuario dar OK na TV
                            sock.setSoTimeout(25000);
                            sendPacketLocked(CMD_AUTH, AUTH_RSAPUBLICKEY, 0, crypto.getPublicKeyPayload());
                        }
                    } else {
                        throw new IOException("Resposta ADB inesperada durante conexao.");
                    }
                }
            } catch (Exception e) {
                closeLocked();
                String msg = e.getMessage() == null ? "" : e.getMessage();
                if (msg.toLowerCase(Locale.ROOT).contains("timed out") || msg.toLowerCase(Locale.ROOT).contains("timeout")) {
                    throw new IOException("Tempo esgotado. Verifique se marcou 'Sempre permitir' e apertou OK na TV.");
                }
                throw e;
            }
        }
    }

    public String execShell(String command) throws Exception {
        synchronized (lock) {
            ensureConnectedLocked();
            int localId = nextStreamId.getAndIncrement();
            String dest = "shell:" + command + "\0";
            try {
                sendPacketLocked(CMD_OPEN, localId, 0, dest.getBytes(StandardCharsets.UTF_8));
                return readShellStreamLocked(localId);
            } catch (IOException io) {
                // Tenta uma reconexao transparente se a sessao caiu
                String ip = connectedIp;
                int port = connectedPort;
                closeLocked();
                if (!ip.isEmpty()) {
                    connect(ip, port);
                    int retryId = nextStreamId.getAndIncrement();
                    sendPacketLocked(CMD_OPEN, retryId, 0, dest.getBytes(StandardCharsets.UTF_8));
                    return readShellStreamLocked(retryId);
                }
                throw io;
            }
        }
    }

    private String readShellStreamLocked(int localId) throws IOException {
        int remoteId = 0;
        ByteArrayOutputStream output = new ByteArrayOutputStream();
        while (true) {
            AdbPacket pkt = readPacketLocked();
            if (pkt.cmd == CMD_OKAY && pkt.arg1 == localId) {
                remoteId = pkt.arg0;
            } else if (pkt.cmd == CMD_WRTE && pkt.arg1 == localId) {
                if (pkt.data.length > 0) {
                    output.write(pkt.data);
                }
                if (remoteId == 0) {
                    remoteId = pkt.arg0;
                }
                sendPacketLocked(CMD_OKAY, localId, remoteId, new byte[0]);
            } else if (pkt.cmd == CMD_CLSE && pkt.arg1 == localId) {
                if (remoteId == 0) {
                    remoteId = pkt.arg0;
                }
                sendPacketLocked(CMD_CLSE, localId, remoteId, new byte[0]);
                break;
            } else if (pkt.cmd == CMD_WRTE && pkt.arg1 != localId) {
                // Ack de eventual stream residual
                sendPacketLocked(CMD_OKAY, pkt.arg1, pkt.arg0, new byte[0]);
            }
        }
        return new String(output.toByteArray(), StandardCharsets.UTF_8);
    }

    private void execFastLocked(String line) throws Exception {
        ensureConnectedLocked();
        if (shellLocalId == 0 || shellRemoteId == 0) {
            int localId = nextStreamId.getAndIncrement();
            sendPacketLocked(CMD_OPEN, localId, 0, "shell:\0".getBytes(StandardCharsets.UTF_8));
            while (true) {
                AdbPacket pkt = readPacketLocked();
                if (pkt.cmd == CMD_OKAY && pkt.arg1 == localId) {
                    shellLocalId = localId;
                    shellRemoteId = pkt.arg0;
                    break;
                } else if (pkt.cmd == CMD_CLSE && pkt.arg1 == localId) {
                    throw new IOException("Shell interativo fechado pela TV.");
                }
            }
        }

        byte[] payload = (line + "\n").getBytes(StandardCharsets.UTF_8);
        sendPacketLocked(CMD_WRTE, shellLocalId, shellRemoteId, payload);

        // Drena respostas pendentes sem travar quando nao houver leitura pendente
        socket.setSoTimeout(350);
        try {
            while (true) {
                AdbPacket pkt = readPacketLocked();
                if (pkt.cmd == CMD_WRTE && pkt.arg1 == shellLocalId) {
                    sendPacketLocked(CMD_OKAY, shellLocalId, shellRemoteId, new byte[0]);
                } else if (pkt.cmd == CMD_CLSE && pkt.arg1 == shellLocalId) {
                    shellLocalId = 0;
                    shellRemoteId = 0;
                    break;
                } else if (pkt.cmd == CMD_OKAY && pkt.arg1 == shellLocalId) {
                    break;
                }
            }
        } catch (IOException ignored) {
        } finally {
            if (socket != null) {
                socket.setSoTimeout(7000);
            }
        }
    }

    public String sendKey(String keyName, boolean longPress) throws Exception {
        String norm = keyName == null ? "" : keyName.trim().toLowerCase(Locale.ROOT);
        Integer codeObj = KEYCODES.get(norm);
        if (codeObj == null) {
            throw new IllegalArgumentException("Tecla desconhecida: " + keyName);
        }

        if ("power".equals(norm) && !longPress) {
            String wake = getWakefulness();
            if (!wake.isEmpty()) {
                boolean awake = "awake".equalsIgnoreCase(wake);
                int code = awake ? KEYCODES.get("sleep") : KEYCODES.get("wake");
                sendShellLine("input keyevent " + code);
                return awake ? "Fire Stick em repouso (Sleep)." : "Fire Stick acordado (Wakeup).";
            }
        }

        int code = codeObj.intValue();
        String cmd = longPress ? ("input keyevent --longpress " + code) : ("input keyevent " + code);
        sendShellLine(cmd);
        return "Comando: " + norm;
    }

    private void sendShellLine(String cmd) throws Exception {
        synchronized (lock) {
            try {
                execFastLocked(cmd);
            } catch (Exception first) {
                String ip = connectedIp;
                int port = connectedPort;
                closeLocked();
                if (ip.isEmpty()) {
                    throw first;
                }
                connect(ip, port);
                execFastLocked(cmd);
            }
        }
    }

    private String getWakefulness() {
        try {
            String outStr = execShell("dumpsys power | grep -m1 mWakefulness=");
            int idx = outStr.indexOf("mWakefulness=");
            if (idx >= 0) {
                String sub = outStr.substring(idx + "mWakefulness=".length()).trim();
                int nl = sub.indexOf('\n');
                if (nl >= 0) {
                    sub = sub.substring(0, nl).trim();
                }
                return sub;
            }
        } catch (Exception ignored) {
        }
        return "";
    }

    public void sendText(String text, boolean pressEnter) throws Exception {
        if (text == null || text.isEmpty()) {
            throw new IllegalArgumentException("Digite algum texto para enviar.");
        }
        String folded = Normalizer.normalize(text, Normalizer.Form.NFKD).replaceAll("\\p{M}+", "");
        StringBuilder clean = new StringBuilder();
        for (int i = 0; i < folded.length(); i++) {
            char ch = folded.charAt(i);
            if (ch >= 32 && ch <= 126) {
                clean.append(ch);
            }
        }
        if (clean.length() == 0) {
            throw new IllegalArgumentException("O texto nao possui caracteres compativeis.");
        }
        String quoted = "'" + clean.toString().replace("'", "'\\''") + "'";
        sendShellLine("input text " + quoted);
        if (pressEnter) {
            sendShellLine("input keyevent 66");
        }
    }

    public List<String> listInstalledPackages(boolean refresh) throws Exception {
        if (packagesCache != null && !refresh) {
            return new ArrayList<String>(packagesCache);
        }
        String raw = execShell("pm list packages");
        List<String> list = new ArrayList<String>();
        for (String line : raw.split("\\r?\\n")) {
            if (line.startsWith("package:")) {
                String pkg = line.substring("package:".length()).trim();
                if (!pkg.isEmpty()) {
                    list.add(pkg);
                }
            }
        }
        Collections.sort(list);
        packagesCache = list;
        return new ArrayList<String>(list);
    }

    public String resolveAppPackage(String appIdOrPkg, Map<String, String> resolvedCache) {
        if (resolvedCache != null && resolvedCache.containsKey(appIdOrPkg)) {
            String cached = resolvedCache.get(appIdOrPkg);
            if (cached != null && !cached.isEmpty()) {
                return cached;
            }
        }

        AppDef targetDef = null;
        for (AppDef def : DEFAULT_APPS) {
            if (def.id.equals(appIdOrPkg)) {
                targetDef = def;
                break;
            }
        }
        if (targetDef == null) {
            return appIdOrPkg;
        }

        try {
            List<String> installed = listInstalledPackages(true);
            Set<String> installedSet = new HashSet<String>(installed);
            for (String cand : targetDef.packages) {
                if (installedSet.contains(cand)) {
                    if (resolvedCache != null) {
                        resolvedCache.put(appIdOrPkg, cand);
                    }
                    return cand;
                }
            }
            for (String kw : targetDef.keywords) {
                for (String pkg : installed) {
                    if (pkg.toLowerCase(Locale.ROOT).contains(kw)) {
                        if (resolvedCache != null) {
                            resolvedCache.put(appIdOrPkg, pkg);
                        }
                        return pkg;
                    }
                }
            }
        } catch (Exception ignored) {
        }
        return targetDef.packages[0];
    }

    public String launchApp(String appIdOrPkg, Map<String, String> resolvedCache) throws Exception {
        if ("settings".equals(appIdOrPkg)) {
            execShell("am start -a android.settings.SETTINGS");
            return "Configuracoes";
        }

        String pkg = resolveAppPackage(appIdOrPkg, resolvedCache);
        if (!pkg.matches("[A-Za-z0-9._-]+")) {
            throw new IllegalArgumentException("Nome de pacote invalido.");
        }

        String[] categories = new String[] {
            "android.intent.category.LEANBACK_LAUNCHER",
            "android.intent.category.LAUNCHER"
        };

        for (String cat : categories) {
            String outComp = execShell(
                "cmd package resolve-activity -a android.intent.action.MAIN -c " + cat + " --brief " + pkg
            );
            String component = extractComponent(outComp, pkg);
            if (!component.isEmpty()) {
                String startOut = execShell(
                    "am start -a android.intent.action.MAIN -c " + cat + " -n " + component
                );
                if (!startOut.contains("Error:")) {
                    return pkg;
                }
            }

            String monkeyOut = execShell("monkey -p " + pkg + " -c " + cat + " 1");
            if (monkeyOut.contains("Events injected: 1")) {
                return pkg;
            }
        }

        String genericComp = extractComponent(execShell("cmd package resolve-activity --brief " + pkg), pkg);
        if (!genericComp.isEmpty()) {
            String startOut = execShell("am start -n " + genericComp);
            if (!startOut.contains("Error:")) {
                return pkg;
            }
        }

        if ("prime".equals(appIdOrPkg)) {
            String pvOut = execShell("am start -a android.intent.action.VIEW -p " + pkg + " -d amzn://avod");
            if (!pvOut.contains("Error:")) {
                return pkg;
            }
        }

        throw new IOException("Nao foi possivel abrir o aplicativo (" + pkg + ").");
    }

    private static String extractComponent(String text, String pkg) {
        if (text == null) {
            return "";
        }
        String comp = "";
        for (String raw : text.split("\\r?\\n")) {
            String line = raw.trim();
            if (line.contains("/") && line.contains(pkg)) {
                comp = line;
            }
        }
        return comp;
    }

    public static List<String> discoverDevices(int port, String hintLocalIp) {
        final int targetPort = (port >= 1 && port <= 65535) ? port : DEFAULT_PORT;
        Set<String> localIps = getLocalIpv4Addresses();
        if (hintLocalIp != null && hintLocalIp.matches("\\d+\\.\\d+\\.\\d+\\.\\d+") && !"0.0.0.0".equals(hintLocalIp)) {
            localIps.add(hintLocalIp);
        }
        Set<String> prefixes = new HashSet<String>();
        for (String ip : localIps) {
            int lastDot = ip.lastIndexOf('.');
            if (lastDot > 0) {
                prefixes.add(ip.substring(0, lastDot));
            }
        }
        if (prefixes.isEmpty()) {
            return Collections.emptyList();
        }

        List<String> candidates = new ArrayList<String>();
        for (String prefix : prefixes) {
            for (int host = 1; host <= 254; host++) {
                String ip = prefix + "." + host;
                if (!localIps.contains(ip)) {
                    candidates.add(ip);
                }
            }
        }

        ExecutorService pool = Executors.newFixedThreadPool(64);
        List<Future<String>> futures = new ArrayList<Future<String>>(candidates.size());
        for (final String ip : candidates) {
            futures.add(pool.submit(new Callable<String>() {
                @Override
                public String call() {
                    Socket s = new Socket();
                    try {
                        s.connect(new InetSocketAddress(ip, targetPort), 380);
                        return ip;
                    } catch (IOException e) {
                        return null;
                    } finally {
                        try {
                            s.close();
                        } catch (IOException ignored) {
                        }
                    }
                }
            }));
        }

        List<String> found = new ArrayList<String>();
        for (Future<String> f : futures) {
            try {
                String res = f.get();
                if (res != null) {
                    found.add(res);
                }
            } catch (Exception ignored) {
            }
        }
        pool.shutdownNow();
        Collections.sort(found);
        return found;
    }

    public static List<String> discoverDevices(int port) {
        return discoverDevices(port, null);
    }

    public static Set<String> getLocalIpv4Addresses() {
        Set<String> ips = new HashSet<String>();
        try {
            java.net.DatagramSocket ds = new java.net.DatagramSocket();
            try {
                ds.connect(InetAddress.getByName("8.8.8.8"), 80);
                InetAddress local = ds.getLocalAddress();
                if (local instanceof Inet4Address && !local.isLoopbackAddress()) {
                    String host = local.getHostAddress();
                    if (host != null && !"0.0.0.0".equals(host)) {
                        ips.add(host);
                    }
                }
            } finally {
                ds.close();
            }
        } catch (Exception ignored) {
        }

        try {
            Enumeration<NetworkInterface> ifaces = NetworkInterface.getNetworkInterfaces();
            while (ifaces != null && ifaces.hasMoreElements()) {
                try {
                    NetworkInterface nif = ifaces.nextElement();
                    if (nif.isLoopback()) {
                        continue;
                    }
                    Enumeration<InetAddress> addrs = nif.getInetAddresses();
                    while (addrs != null && addrs.hasMoreElements()) {
                        InetAddress addr = addrs.nextElement();
                        if (addr instanceof Inet4Address && !addr.isLoopbackAddress()) {
                            ips.add(addr.getHostAddress());
                        }
                    }
                } catch (Exception ignored) {
                }
            }
        } catch (Exception ignored) {
        }
        return ips;
    }

    public static String validateHost(String host) {
        String clean = host == null ? "" : host.trim();
        if (clean.isEmpty()) {
            throw new IllegalArgumentException("Informe o IP do Fire TV Stick.");
        }
        if (!clean.matches("[A-Za-z0-9._:-]{1,128}")) {
            throw new IllegalArgumentException("Endereco IP invalido.");
        }
        return clean;
    }

    private void ensureConnectedLocked() throws Exception {
        if (socket == null || socket.isClosed() || !socket.isConnected()) {
            if (!connectedIp.isEmpty()) {
                connect(connectedIp, connectedPort);
            } else {
                throw new IOException("Fire Stick nao conectado.");
            }
        }
    }

    private void sendPacketLocked(int cmd, int arg0, int arg1, byte[] data) throws IOException {
        byte[] payload = data == null ? new byte[0] : data;
        int crc = 0;
        for (byte b : payload) {
            crc += (b & 0xFF);
        }
        ByteBuffer hdr = ByteBuffer.allocate(24).order(ByteOrder.LITTLE_ENDIAN);
        hdr.putInt(cmd);
        hdr.putInt(arg0);
        hdr.putInt(arg1);
        hdr.putInt(payload.length);
        hdr.putInt(crc);
        hdr.putInt(cmd ^ 0xFFFFFFFF);
        out.write(hdr.array());
        if (payload.length > 0) {
            out.write(payload);
        }
        out.flush();
    }

    private AdbPacket readPacketLocked() throws IOException {
        byte[] hdrBytes = new byte[24];
        in.readFully(hdrBytes);
        ByteBuffer hdr = ByteBuffer.wrap(hdrBytes).order(ByteOrder.LITTLE_ENDIAN);
        int cmd = hdr.getInt();
        int arg0 = hdr.getInt();
        int arg1 = hdr.getInt();
        int len = hdr.getInt();
        hdr.getInt(); // crc
        int magic = hdr.getInt();
        if (magic != (cmd ^ 0xFFFFFFFF)) {
            throw new IOException("Cabecalho ADB corrompido.");
        }
        if (len < 0 || len > 1024 * 1024) {
            throw new IOException("Tamanho de pacote ADB invalido: " + len);
        }
        byte[] data = new byte[len];
        if (len > 0) {
            in.readFully(data);
        }
        return new AdbPacket(cmd, arg0, arg1, data);
    }

    private static String parseDeviceBanner(byte[] data) {
        if (data == null || data.length == 0) {
            return "Fire Stick";
        }
        String raw = new String(data, StandardCharsets.UTF_8).replace("\0", "");
        Map<String, String> kv = new LinkedHashMap<String, String>();
        for (String part : raw.split("[;:]")) {
            int eq = part.indexOf('=');
            if (eq > 0) {
                kv.put(part.substring(0, eq).trim(), part.substring(eq + 1).trim());
            }
        }
        if (kv.containsKey("ro.product.model")) {
            return kv.get("ro.product.model");
        }
        if (kv.containsKey("ro.product.device")) {
            return kv.get("ro.product.device");
        }
        return raw;
    }
}
