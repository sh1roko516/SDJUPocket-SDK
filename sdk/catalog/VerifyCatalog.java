import java.io.*;
import java.security.*;
import java.security.interfaces.ECPublicKey;
import java.security.spec.*;
import java.util.Arrays;
import static java.nio.charset.StandardCharsets.UTF_8;

/** Public verification only. Read the exact byte snapshots checked by sdkit, with no file paths. */
class VerifyCatalog {
    private static byte[] field(DataInputStream input, int limit) throws IOException {
        int n = input.readInt();
        if (n < 1 || n > limit) throw new IOException("Invalid length");
        var bytes = new byte[n];
        input.readFully(bytes);
        return bytes;
    }

    public static void main(String[] args) throws Exception {
        var input = new DataInputStream(new BufferedInputStream(System.in));
        var curve = AlgorithmParameters.getInstance("EC");
        curve.init(new ECGenParameterSpec("secp256r1"));
        var p = curve.getParameterSpec(ECParameterSpec.class);
        var factory = KeyFactory.getInstance("EC");
        var verifier = Signature.getInstance("SHA256withECDSA");
        for (int i = 0; i <= 68; i++) {
            int code = input.readUnsignedByte();
            if (code == 0 && i > 0 && input.read() == -1) {
                System.out.println("verified");
                return;
            }
            String kind = switch (code) {
                case 1 -> "catalog";
                case 2 -> "catalog rotation";
                case 3 -> "plugin";
                default -> throw new IOException("Unknown record");
            };
            var encoded = field(input, 384);
            var key = (ECPublicKey) factory.generatePublic(new X509EncodedKeySpec(encoded));
            var k = key.getParams();
            if (!Arrays.equals(encoded, key.getEncoded()) || !p.getCurve().equals(k.getCurve())
                    || !p.getGenerator().equals(k.getGenerator()) || !p.getOrder().equals(k.getOrder())
                    || p.getCofactor() != k.getCofactor()) throw new InvalidKeyException();
            verifier.initVerify(key);
            verifier.update(("SDJUPocket " + kind + " v1\n").getBytes(UTF_8));
            verifier.update(field(input, 4 * 1024 * 1024));
            if (!verifier.verify(field(input, 72))) throw new SignatureException();
        }
        throw new IOException("Too many records");
    }
}
