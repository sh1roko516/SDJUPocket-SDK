// JDK 17+ single-file example. The only keys accepted are dedicated catalog key stores.
import java.io.Console;
import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardOpenOption;
import java.security.*;
import java.security.interfaces.ECPublicKey;
import java.security.spec.ECGenParameterSpec;
import java.security.spec.ECParameterSpec;
import java.util.*;

import static java.nio.charset.StandardCharsets.UTF_8;

class SignCatalog {
    private static final String ALIAS = "sdjupocket-catalog-v1";
    private static final int PACKAGE_LIMIT = 4 * 1024 * 1024;
    private static final int INDEX_LIMIT = 256 * 1024;
    private final Properties config = new Properties() {
        @Override public synchronized Object put(Object key, Object value) {
            if (containsKey(key)) throw new IllegalArgumentException("Duplicate field: " + key);
            return super.put(key, value);
        }
    };

    public static void main(String[] args) throws Exception {
        if ((args.length != 4 && args.length != 5) || (args.length == 5 && args[3].startsWith("--"))) {
            throw new IllegalArgumentException(
                "Usage: java SignCatalog.java metadata.properties packageDir output.json " +
                "(--unsigned | --demo | current.catalog.p12 [previous.catalog.p12])"
            );
        }
        new SignCatalog().publish(args);
    }

    private void publish(String[] args) throws Exception {
        Path metadata = Path.of(args[0]);
        Path folder = Path.of(args[1]).toRealPath();
        Path output = Path.of(args[2]);
        if (!metadata.toString().endsWith(".properties") || !output.toString().endsWith(".json"))
            throw new IllegalArgumentException("Expected .properties input and .json output");
        try (var reader = Files.newBufferedReader(metadata, UTF_8)) {
            config.load(reader);
        }
        boolean unsigned = "--unsigned".equals(args[3]);
        KeyPair current = unsigned ? null : "--demo".equals(args[3]) ? demo() : key(Path.of(args[3]));
        KeyPair previous = args.length == 5 ? key(Path.of(args[4])) : null;
        String fingerprint = unsigned ? "" : digest(current.getPublic().getEncoded());
        Set<String> retired = new LinkedHashSet<>(csv("retiredKeys"));
        if (unsigned && !retired.isEmpty()) throw new IllegalArgumentException("Unsigned catalog cannot retire keys");
        if (previous != null) retired.add(digest(previous.getPublic().getEncoded()));
        if (retired.size() > 64 || retired.stream().anyMatch(key -> !key.matches("[0-9a-f]{64}")))
            throw new IllegalArgumentException("Invalid retired keys");
        if (retired.contains(fingerprint)) throw new IllegalArgumentException("Retired signing key");
        long now = System.currentTimeMillis();
        long expires = now + number("validDays", 31) * 86_400_000L;
        int count = number("entries", 64);
        var body = new StringJoiner(",", "{", "}");
        body.add("\"schema\":1");
        if (!unsigned) {
            body.add("\"publicKey\":" + quote(b64(current.getPublic().getEncoded())));
            if (previous != null) body.add("\"previousKey\":" + quote(b64(previous.getPublic().getEncoded())));
            body.add("\"retiredKeys\":" + array(retired));
        }
        body.add("\"sequence\":" + number("sequence", Integer.MAX_VALUE));
        body.add("\"issuedAtMillis\":" + quote(Long.toString(now)));
        body.add("\"expiresAtMillis\":" + quote(Long.toString(expires)));
        for (var field : List.of("source", "contact", "review")) body.add(quote(field) + ":" + quote(get(field)));
        var entries = new StringJoiner(",", "[", "]");
        for (int i = 1; i <= count; i++) entries.add(entry(i + ".", folder, current, now));
        body.add("\"entries\":" + entries);
        if (!config.isEmpty()) throw new IllegalArgumentException("Unknown fields: " + config.keySet());

        byte[] payload = body.toString().getBytes(UTF_8);
        byte[] result = unsigned ? payload : envelope(payload, current, previous);
        if (result.length > INDEX_LIMIT) throw new IllegalArgumentException("Catalog exceeds 256 KiB");
        Files.write(output, result, StandardOpenOption.CREATE_NEW);
        if (unsigned) {
            System.out.println("Unsigned community index. Package digests do not establish publisher identity.");
        } else {
            System.out.println("Publisher SHA-256 " + fingerprint);
            System.out.println("Retired keys " + String.join(",", retired));
        }
        System.out.println("Created " + output.getFileName());
    }

    private static byte[] envelope(byte[] payload, KeyPair current, KeyPair previous) throws Exception {
        String encoded = b64(payload);
        var chunks = new StringJoiner(",", "[", "]");
        for (int i = 0; i < encoded.length(); i += 512) {
            chunks.add(quote(encoded.substring(i, Math.min(i + 512, encoded.length()))));
        }
        var envelope = new StringJoiner(",", "{", "}");
        envelope.add("\"payload\":" + chunks);
        envelope.add("\"signature\":" + sign(current, "catalog", payload));
        if (previous != null) envelope.add("\"rotation\":" + sign(previous, "catalog rotation", payload));
        return envelope.toString().getBytes(UTF_8);
    }

    private String entry(String prefix, Path folder, KeyPair publisher, long now) throws Exception {
        String name = get(prefix + "file");
        if (!name.matches("[a-zA-Z0-9][a-zA-Z0-9._-]{0,119}\\.sdplugin") || name.contains(".."))
            throw new IllegalArgumentException("Invalid package name");
        Path file = folder.resolve(name).toRealPath();
        if (!file.getParent().equals(folder) || !file.getFileName().toString().equals(name) ||
            !Files.isRegularFile(file)) throw new IOException("Expected a local package");
        byte[] bytes;
        try (var input = Files.newInputStream(file)) {
            bytes = input.readNBytes(PACKAGE_LIMIT + 1);
        }
        if (bytes.length == 0 || bytes.length > PACKAGE_LIMIT) throw new IOException("Invalid package size");
        String hash = digest(bytes);
        if (!hash.equals(get(prefix + "sha256"))) throw new IllegalArgumentException("Review digest mismatch for " + name);

        var channel = config.getProperty(prefix + "channel", "");
        var status = config.getProperty(prefix + "status", "");
        if (!List.of("stable", "preview").contains(channel) ||
                !List.of("active", "delisted", "revoked").contains(status) ||
                (!"active".equals(status) && !config.containsKey(prefix + "reason")))
            throw new IllegalArgumentException("Check channel, status and reason for " + name);
        var row = new StringJoiner(",", "{", "}");
        for (var field : List.of("id", "name", "author", "version", "channel", "minSafeVersion", "status",
                                 "category", "dataUse", "changes")) {
            row.add(quote(field) + ":" + quote(get(prefix + field)));
        }
        if (config.containsKey(prefix + "reason")) row.add("\"reason\":" + quote(get(prefix + "reason")));
        String updated = get(prefix + "updatedAtMillis");
        if (!updated.matches("[1-9][0-9]{12}") || Long.parseLong(updated) > now)
            throw new IllegalArgumentException("Expected a past 13-digit timestamp");
        row.add("\"updatedAtMillis\":" + quote(updated));
        row.add("\"apiMin\":" + number(prefix + "apiMin", Integer.MAX_VALUE));
        row.add("\"apiMax\":" + number(prefix + "apiMax", Integer.MAX_VALUE));
        row.add("\"permissions\":" + array(csv(prefix + "permissions")));
        row.add("\"revokedVersions\":" + array(csv(prefix + "revokedVersions")));
        row.add("\"file\":" + quote(name));
        row.add("\"size\":" + bytes.length);
        row.add("\"sha256\":" + quote(hash));
        if (publisher != null) row.add("\"signature\":" + sign(publisher, "plugin", bytes));
        return row.toString();
    }

    private String get(String name) {
        String value = (String) config.remove(name);
        if (value == null || value.isBlank()) throw new IllegalArgumentException("Missing field: " + name);
        int limit = switch (name.substring(name.lastIndexOf('.') + 1)) {
            case "category" -> 48;
            case "name", "author" -> 64;
            case "contact" -> 128;
            case "review", "reason", "dataUse" -> 256;
            case "changes" -> 512;
            default -> 96;
        };
        if (value.length() > limit) throw new IllegalArgumentException("Field too long: " + name);
        return value;
    }

    private int number(String name, int max) {
        int value = Integer.parseInt(get(name));
        if (value < 1 || value > max) throw new IllegalArgumentException("Out of range: " + name);
        return value;
    }

    private List<String> csv(String name) {
        String value = (String) config.remove(name);
        if (value == null) throw new IllegalArgumentException("Missing list: " + name);
        List<String> items = value.isBlank() ? List.of() : Arrays.stream(value.split(",", -1)).map(String::strip).toList();
        int limit = name.endsWith("permissions") ? 16 : name.endsWith("revokedVersions") ? 32 : 64;
        if (items.size() > limit || new LinkedHashSet<>(items).size() != items.size())
            throw new IllegalArgumentException("Duplicate or excessive list entries: " + name);
        return items;
    }

    private static String array(Collection<String> values) {
        var result = new StringJoiner(",", "[", "]");
        for (var item : values) result.add(quote(item));
        return result.toString();
    }

    private static String quote(String value) {
        if (value.isBlank() || value.codePoints().anyMatch(cp -> Character.isISOControl(cp) ||
                cp == '<' || cp == '>' || cp == 0x2028 || cp == 0x2029 ||
                Character.getType(cp) == Character.FORMAT || Character.getType(cp) == Character.SURROGATE))
            throw new IllegalArgumentException("Expected single-line text");
        return "\"" + value.replace("\\", "\\\\").replace("\"", "\\\"") + "\"";
    }

    private static KeyPair demo() throws GeneralSecurityException {
        System.err.println("DEMO: new in-memory test key, never use for persistent distribution.");
        var keys = KeyPairGenerator.getInstance("EC");
        keys.initialize(new ECGenParameterSpec("secp256r1"));
        return keys.generateKeyPair();
    }

    private static KeyPair key(Path path) throws Exception {
        Path file = path.toRealPath();
        if (!file.getFileName().toString().endsWith(".catalog.p12") || !Files.isRegularFile(file))
            throw new IllegalArgumentException("Dedicated *.catalog.p12 required");
        Console console = System.console();
        if (console == null) throw new IllegalStateException("An interactive terminal is required");
        char[] password = console.readPassword("Password for %s: ", file.getFileName());
        if (password == null) throw new IOException("Cancelled");
        try (var input = Files.newInputStream(file)) {
            var store = KeyStore.getInstance("PKCS12");
            store.load(input, password);
            if (store.size() != 1 || !store.isKeyEntry(ALIAS))
                throw new GeneralSecurityException("Expected one catalog identity named " + ALIAS);
            var pub = store.getCertificate(ALIAS).getPublicKey();
            var params = AlgorithmParameters.getInstance("EC");
            params.init(new ECGenParameterSpec("secp256r1"));
            if (!(pub instanceof ECPublicKey ec) ||
                !ec.getParams().getCurve().equals(params.getParameterSpec(ECParameterSpec.class).getCurve()))
                throw new GeneralSecurityException("Expected a dedicated P-256 key");
            return new KeyPair(pub, (PrivateKey) store.getKey(ALIAS, password));
        } finally {
            Arrays.fill(password, '\0');
        }
    }

    private static String sign(KeyPair key, String kind, byte[] bytes) throws GeneralSecurityException {
        var signature = Signature.getInstance("SHA256withECDSA");
        signature.initSign(key.getPrivate());
        signature.update(("SDJUPocket " + kind + " v1\n").getBytes(UTF_8));
        signature.update(bytes);
        return quote(b64(signature.sign()));
    }

    private static String b64(byte[] data) {
        return Base64.getEncoder().encodeToString(data);
    }

    private static String digest(byte[] data) throws GeneralSecurityException {
        return HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256").digest(data));
    }
}
