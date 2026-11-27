package dev.m2sguard;
import java.util.zip.*;
import org.objectweb.asm.*;
import org.objectweb.asm.tree.*;
import org.objectweb.asm.tree.analysis.*;
public final class BindingAudit {
    public static void main(String[] paths) throws Exception {
        for (String path : paths) try (ZipFile zip = new ZipFile(path)) {
            var entry = zip.getEntry(GuardTransformer.FREETYPE + ".class");
            if (entry == null) continue;
            ClassNode node = new ClassNode(); new ClassReader(zip.getInputStream(entry)).accept(node, 0);
            int n = GuardTransformer.transformBinding(node);
            for (var method : node.methods) if (method.instructions.size() > 0) {
                method.maxStack += 16;
                new Analyzer<>(new BasicVerifier()).analyze(node.name, method);
            }
            System.out.println("binding_pass " + path + " hooks=" + n);
        }
    }
}
