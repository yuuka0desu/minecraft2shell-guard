package dev.m2sguard;

import java.nio.file.*;
import java.util.*;
import java.util.zip.*;
import com.google.gson.*;
import org.objectweb.asm.*;
import org.objectweb.asm.tree.*;
import org.objectweb.asm.tree.analysis.*;

public final class AuditMain {
    static final Set<String> LOADS = Set.of("FT_Load_Glyph", "FT_Load_Char", "FT_Get_Advance", "FT_Get_Advances");
    public static void main(String[] args) throws Exception {
        var root = Path.of(args[0]);
        var input = new JsonParser().parse(Files.readString(root.resolve("compatibility-input.json"))).getAsJsonObject();
        JsonArray rows = new JsonArray();
        boolean ok = true;
        for (JsonElement element : input.getAsJsonArray("versions")) {
            var version = element.getAsJsonObject();
            var row = new JsonObject(); row.add("version", version.get("version")); row.add("freetype", version.get("freetype"));
            var reverse = new HashMap<String, String>();
            for (var e : version.getAsJsonObject("targets").entrySet()) reverse.put(e.getValue().getAsString().replace('.', '/'), e.getKey());
            JsonArray calls = new JsonArray();
            boolean passed = true;
            int total = 0;
            Set<String> found = new HashSet<>();
            try (ZipFile zip = new ZipFile(version.get("client").getAsString())) {
                var entries = zip.entries();
                while (entries.hasMoreElements()) {
                    var entry = entries.nextElement();
                    if (!entry.getName().endsWith(".class")) continue;
                    byte[] bytes = zip.getInputStream(entry).readAllBytes();
                    // Most classes have no FreeType references; still scan all classes, not just known targets.
                    if (!new String(bytes, java.nio.charset.StandardCharsets.ISO_8859_1).contains(GuardTransformer.FREETYPE)) continue;
                    ClassNode node = new ClassNode(); new ClassReader(bytes).accept(node, 0);
                    int relevant = 0;
                    for (var method : node.methods) for (var insn : method.instructions) {
                        if (insn instanceof MethodInsnNode call && call.owner.equals(GuardTransformer.FREETYPE)) {
                            JsonObject c = new JsonObject();
                            String name = reverse.getOrDefault(node.name, node.name.replace('/', '.'));
                            c.addProperty("class", name); c.addProperty("method", method.name); c.addProperty("call", call.name + call.desc); calls.add(c);
                            if (LOADS.contains(call.name) || call.name.startsWith("FTC_") || call.name.startsWith("nFT_Load") || call.name.startsWith("nFT_Get_Advance")) {
                                relevant++; found.add(name);
                                if (!Set.of("com.mojang.blaze3d.font.TrueTypeGlyphProvider", "com.mojang.blaze3d.platform.NativeImage").contains(name)) passed = false;
                            }
                        }
                    }
                    if (relevant > 0) {
                        try {
                            int n = GuardTransformer.transformMinecraft(node);
                            total += n;
                            for (var method : node.methods) if (method.instructions.size() > 0) {
                                method.maxStack += 16;
                                new Analyzer<>(new BasicVerifier()).analyze(node.name, method);
                            }
                        } catch (Exception e) { passed = false; row.addProperty("error", e.toString()); }
                    }
                }
            }
            passed &= found.containsAll(Set.of("com.mojang.blaze3d.font.TrueTypeGlyphProvider", "com.mojang.blaze3d.platform.NativeImage"));
            row.addProperty("static_pass", passed); row.addProperty("patched_calls", total); row.add("all_freetype_calls", calls);
            row.addProperty("live_status", "not_tested"); rows.add(row); ok &= passed;
            System.out.println(version.get("version") + " static_pass=" + passed + " patched=" + total);
        }
        Files.writeString(root.resolve("compatibility-report.json"), new GsonBuilder().setPrettyPrinting().create().toJson(rows));
        if (!ok) throw new AssertionError("Compatibility failures; see compatibility-report.json");
    }
}
