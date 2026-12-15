package com.beet.firestickremote;

import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.IOException;
import java.math.BigInteger;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.nio.charset.StandardCharsets;
import java.security.KeyFactory;
import java.security.KeyPair;
import java.security.KeyPairGenerator;
import java.security.PrivateKey;
import java.security.PublicKey;
import java.security.interfaces.RSAPublicKey;
import java.security.spec.PKCS8EncodedKeySpec;
import java.security.spec.X509EncodedKeySpec;
import java.util.Base64;
import javax.crypto.Cipher;

/**
 * Gerencia o par de chaves RSA-2048 e assinatura PKCS#1 v1.5 para autenticação ADB TCP.
 */
public final class AdbCrypto {
    private static final int KEY_LENGTH_BITS = 2048;
    private static final int KEY_LENGTH_WORDS = KEY_LENGTH_BITS / 32; // 64 words
    private static final byte[] SHA1_DIGEST_INFO_PREFIX = new byte[] {
        0x30, 0x21, 0x30, 0x09, 0x06, 0x05, 0x2b, 0x0e,
        0x03, 0x02, 0x1a, 0x05, 0x00, 0x04, 0x14
    };

    private final KeyPair keyPair;
    private final byte[] adbPublicKeyPayload;

    private AdbCrypto(KeyPair pair, String identity) throws Exception {
        this.keyPair = pair;
        this.adbPublicKeyPayload = buildAdbPublicKeyPayload((RSAPublicKey) pair.getPublic(), identity);
    }

    public static AdbCrypto loadOrGenerate(File keyDir, String identity) throws Exception {
        if (!keyDir.exists()) {
            keyDir.mkdirs();
        }
        File privFile = new File(keyDir, "firestick_adbkey.pkcs8");
        File pubFile = new File(keyDir, "firestick_adbkey.x509");

        if (privFile.exists() && pubFile.exists()) {
            try {
                byte[] privBytes = readAll(privFile);
                byte[] pubBytes = readAll(pubFile);
                KeyFactory kf = KeyFactory.getInstance("RSA");
                PrivateKey priv = kf.generatePrivate(new PKCS8EncodedKeySpec(privBytes));
                PublicKey pub = kf.generatePublic(new X509EncodedKeySpec(pubBytes));
                return new AdbCrypto(new KeyPair(pub, priv), identity);
            } catch (Exception ignored) {
                // Regenera chave se arquivo antigo estiver corrompido
            }
        }

        KeyPairGenerator gen = KeyPairGenerator.getInstance("RSA");
        gen.initialize(KEY_LENGTH_BITS);
        KeyPair pair = gen.generateKeyPair();
        writeAll(privFile, pair.getPrivate().getEncoded());
        writeAll(pubFile, pair.getPublic().getEncoded());
        return new AdbCrypto(pair, identity);
    }

    public byte[] getPublicKeyPayload() {
        return adbPublicKeyPayload;
    }

    public byte[] signToken(byte[] token) throws Exception {
        byte[] digestInfo = new byte[SHA1_DIGEST_INFO_PREFIX.length + token.length];
        System.arraycopy(SHA1_DIGEST_INFO_PREFIX, 0, digestInfo, 0, SHA1_DIGEST_INFO_PREFIX.length);
        System.arraycopy(token, 0, digestInfo, SHA1_DIGEST_INFO_PREFIX.length, token.length);

        Cipher cipher = Cipher.getInstance("RSA/ECB/PKCS1Padding");
        cipher.init(Cipher.ENCRYPT_MODE, keyPair.getPrivate());
        return cipher.doFinal(digestInfo);
    }

    /**
     * Codifica RSAPublicKey no formato binario de 524 bytes esperado pelo daemon adbd:
     * [modulus_size_words (4B)] [n0inv (4B)] [modulus[64] LE] [rr[64] LE] [exponent (4B)]
     */
    public static byte[] encodeAdbPublicKeyStruct(RSAPublicKey pub) {
        BigInteger n = pub.getModulus();
        BigInteger r32 = BigInteger.ONE.shiftLeft(32);
        BigInteger n0inv = n.mod(r32).modInverse(r32).negate().mod(r32);

        BigInteger r = BigInteger.ONE.shiftLeft(KEY_LENGTH_BITS);
        BigInteger rr = r.multiply(r).mod(n);

        ByteBuffer buf = ByteBuffer.allocate(524).order(ByteOrder.LITTLE_ENDIAN);
        buf.putInt(KEY_LENGTH_WORDS);
        buf.putInt((int) n0inv.longValue());

        BigInteger tmpN = n;
        for (int i = 0; i < KEY_LENGTH_WORDS; i++) {
            buf.putInt((int) tmpN.mod(r32).longValue());
            tmpN = tmpN.shiftRight(32);
        }

        BigInteger tmpRR = rr;
        for (int i = 0; i < KEY_LENGTH_WORDS; i++) {
            buf.putInt((int) tmpRR.mod(r32).longValue());
            tmpRR = tmpRR.shiftRight(32);
        }

        buf.putInt(pub.getPublicExponent().intValue());
        return buf.array();
    }

    private static byte[] buildAdbPublicKeyPayload(RSAPublicKey pub, String identity) {
        byte[] rawStruct = encodeAdbPublicKeyStruct(pub);
        String b64 = Base64.getEncoder().encodeToString(rawStruct);
        String full = b64 + " " + identity + "\0";
        return full.getBytes(StandardCharsets.UTF_8);
    }

    private static byte[] readAll(File f) throws IOException {
        FileInputStream in = new FileInputStream(f);
        try {
            ByteArrayOutputStream out = new ByteArrayOutputStream();
            byte[] buf = new byte[4096];
            int n;
            while ((n = in.read(buf)) != -1) {
                out.write(buf, 0, n);
            }
            return out.toByteArray();
        } finally {
            in.close();
        }
    }

    private static void writeAll(File f, byte[] data) throws IOException {
        FileOutputStream out = new FileOutputStream(f);
        try {
            out.write(data);
        } finally {
            out.close();
        }
    }
}
