package dev.m2sguard;
import org.junit.jupiter.api.Test;
import org.objectweb.asm.*;
import org.objectweb.asm.tree.*;
import org.objectweb.asm.tree.analysis.*;
import static org.junit.jupiter.api.Assertions.*;

class GuardTransformerTest implements Opcodes {
    @Test void exhaustiveLowFlags() {
        for (int f = 0; f < 65536; f++) {
            int safe = GuardTransformer.safeFlags(f);
            assertEquals(GuardTransformer.REQUIRED, safe & GuardTransformer.REQUIRED);
            assertEquals(0, safe & GuardTransformer.FORCE_AUTOHINT);
            assertEquals(f & ~(GuardTransformer.REQUIRED | GuardTransformer.FORCE_AUTOHINT), safe & ~(GuardTransformer.REQUIRED | GuardTransformer.FORCE_AUTOHINT));
            assertEquals(safe, GuardTransformer.safeFlags(safe));
        }
    }
    @Test void signedAndHighBits() {
        for (int f : new int[]{Integer.MIN_VALUE, Integer.MAX_VALUE, -1, 0x12345678})
            assertEquals((f | 0x8002) & ~0x20, GuardTransformer.safeFlags(f));
    }
    @Test void missingBindingFails() { assertThrows(IllegalStateException.class, () -> GuardTransformer.transformBinding(new ClassNode())); }
    @Test void missingMinecraftCallsFails() { assertThrows(IllegalStateException.class, () -> GuardTransformer.transformMinecraft(new ClassNode())); }
    @Test void unknownDescriptorFails() {
        ClassNode c = fixture("(Ljava/lang/Object;II)I");
        assertThrows(IllegalStateException.class, () -> GuardTransformer.transformMinecraft(c));
    }
    @Test void patchedCallIsVerifierValid() throws Exception {
        ClassNode c = fixture("(Lorg/lwjgl/util/freetype/FT_Face;II)I");
        assertEquals(1, GuardTransformer.transformMinecraft(c));
        MethodNode m = c.methods.getFirst(); m.maxStack = 20;
        new Analyzer<>(new BasicVerifier()).analyze(c.name, m);
        assertTrue(c.fields.stream().anyMatch(f -> f.name.equals("m2sguard$executed")));
    }
    @Test void emittedFlagsExecuteCorrectly() throws Exception {
        ClassNode c = fixture("(Lorg/lwjgl/util/freetype/FT_Face;II)I");
        c.access = ACC_PUBLIC;
        GuardTransformer.transformMinecraft(c);
        MethodNode load = c.methods.getFirst();
        // Replace only the native call with a return of its actual patched flags.
        for (var insn : load.instructions.toArray()) if (insn instanceof MethodInsnNode call && call.owner.equals(GuardTransformer.FREETYPE)) {
            InsnList keep = new InsnList();
            keep.add(new VarInsnNode(ISTORE, 0)); keep.add(new InsnNode(POP2)); keep.add(new VarInsnNode(ILOAD, 0));
            load.instructions.insertBefore(call, keep); load.instructions.remove(call);
        }
        load.maxLocals = 1;
        ClassWriter writer = new ClassWriter(ClassWriter.COMPUTE_FRAMES | ClassWriter.COMPUTE_MAXS);
        c.accept(writer);
        byte[] bytes = writer.toByteArray();
        Class<?> type = new ClassLoader() { Class<?> define() { return defineClass("test.Font", bytes, 0, bytes.length); } }.define();
        assertEquals(0x8002, type.getMethod("load").invoke(null));
        assertEquals("true", System.getProperty("m2sguard.executed.test.Font"));
        System.clearProperty("m2sguard.executed.test.Font");
    }
    static ClassNode fixture(String desc) {
        ClassNode c = new ClassNode(); c.name = "test/Font"; c.superName = "java/lang/Object"; c.version = V21;
        MethodNode m = new MethodNode(ACC_PUBLIC | ACC_STATIC, "load", "()I", null, null);
        m.instructions.add(new InsnNode(ACONST_NULL)); m.instructions.add(new InsnNode(ICONST_1)); m.instructions.add(new InsnNode(ICONST_0));
        m.instructions.add(new MethodInsnNode(INVOKESTATIC, GuardTransformer.FREETYPE, "FT_Load_Glyph", desc, false));
        m.instructions.add(new InsnNode(IRETURN)); m.maxStack = 3; c.methods.add(m); return c;
    }
}
