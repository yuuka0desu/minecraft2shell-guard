package dev.m2sguard;

import java.util.Map;
import java.util.Set;
import org.objectweb.asm.Opcodes;
import org.objectweb.asm.Type;
import org.objectweb.asm.tree.*;

/** Inserts only JDK/LWJGL instructions, avoiding helper visibility across loader modules. */
public final class GuardTransformer implements Opcodes {
    public static final String FREETYPE = "org/lwjgl/util/freetype/FreeType";
    public static final int REQUIRED = 0x2 | 0x8000;
    public static final int FORCE_AUTOHINT = 0x20;
    private static final String WITNESS = "m2sguard$executed";
    private static final Map<String, String> NATIVE_METHODS = Map.of(
        "nFT_Load_Glyph", "(JII)I", "nFT_Load_Char", "(JJI)I",
        "nFT_Get_Advance", "(JIIJ)I", "nFT_Get_Advances", "(JIIIJ)I",
        "nFTC_ImageCache_LookupScaler", "(JJJIJJ)I", "nFTC_SBitCache_LookupScaler", "(JJJIJJ)I",
        "nFTC_ImageCache_Lookup", "(JJIJJ)I", "nFTC_SBitCache_Lookup", "(JJIJJ)I");
    private static final Map<String, Integer> FLAG_ARGS = Map.of(
        "nFT_Load_Glyph", 2, "nFT_Load_Char", 2, "nFT_Get_Advance", 2, "nFT_Get_Advances", 3,
        "nFTC_ImageCache_LookupScaler", 2, "nFTC_SBitCache_LookupScaler", 2);

    private GuardTransformer() {}
    public static int safeFlags(int flags) { return (flags | REQUIRED) & ~FORCE_AUTOHINT; }

    public static int transformBinding(ClassNode node) {
        int count = 0;
        for (var entry : NATIVE_METHODS.entrySet()) {
            MethodNode method = node.methods.stream().filter(m -> m.name.equals(entry.getKey()) && m.desc.equals(entry.getValue())).findFirst()
                .orElseThrow(() -> new IllegalStateException("Unsupported FreeType signature: " + entry));
            if ((method.access & (ACC_STATIC | ACC_NATIVE | ACC_ABSTRACT)) != ACC_STATIC)
                throw new IllegalStateException("FreeType wrapper is not transformable: " + method.name);
            InsnList guard = new InsnList();
            Integer arg = FLAG_ARGS.get(method.name);
            if (arg != null) {
                Type[] args = Type.getArgumentTypes(method.desc);
                int slot = 0;
                for (int i = 0; i < arg; i++) slot += args[i].getSize();
                boolean wide = args[arg].getSort() == Type.LONG;
                guard.add(new VarInsnNode(wide ? LLOAD : ILOAD, slot));
                flags(guard, wide);
                guard.add(new VarInsnNode(wide ? LSTORE : ISTORE, slot));
            } else {
                // FTC_ImageType is caller-owned; change only the flags member, after a null check.
                LabelNode end = new LabelNode();
                guard.add(new VarInsnNode(LLOAD, 2)); guard.add(new InsnNode(LCONST_0));
                guard.add(new InsnNode(LCMP)); guard.add(new JumpInsnNode(IFEQ, end));
                guard.add(new VarInsnNode(LLOAD, 2));
                guard.add(new FieldInsnNode(GETSTATIC, "org/lwjgl/util/freetype/FTC_ImageType", "FLAGS", "I"));
                guard.add(new InsnNode(I2L)); guard.add(new InsnNode(LADD)); guard.add(new InsnNode(DUP2));
                guard.add(new MethodInsnNode(INVOKESTATIC, "org/lwjgl/system/MemoryUtil", "memGetInt", "(J)I", false));
                flags(guard, false);
                guard.add(new MethodInsnNode(INVOKESTATIC, "org/lwjgl/system/MemoryUtil", "memPutInt", "(JI)V", false));
                guard.add(end);
            }
            witness(guard, node);
            method.instructions.insert(guard);
            count++;
        }
        return count;
    }

    public static int transformMinecraft(ClassNode node) {
        int count = 0;
        for (MethodNode method : node.methods) {
            for (AbstractInsnNode insn : method.instructions.toArray()) {
                if (!(insn instanceof MethodInsnNode call) || !call.owner.equals(FREETYPE)) continue;
                if (!Set.of("FT_Load_Glyph", "FT_Load_Char", "FT_Get_Advance", "FT_Get_Advances").contains(call.name)) {
                    if (call.name.startsWith("FTC_") || call.name.startsWith("nFT_Load") || call.name.startsWith("nFT_Get_Advance"))
                        throw new IllegalStateException("Uncovered font call: " + call.name + call.desc);
                    continue;
                }
                String prefix = "(Lorg/lwjgl/util/freetype/FT_Face;";
                String expected = switch (call.name) {
                    case "FT_Load_Glyph" -> prefix + "II)I";
                    case "FT_Load_Char" -> prefix + "JI)I";
                    case "FT_Get_Advance" -> prefix + "IILjava/nio/FloatBuffer;)I";
                    default -> prefix + "IIILjava/nio/FloatBuffer;)I";
                };
                // Additional advance overloads are explicitly unsupported until audited.
                if (call.getOpcode() != INVOKESTATIC || !call.desc.equals(expected))
                    throw new IllegalStateException("Unsupported font call: " + call.name + call.desc);
                InsnList guard = new InsnList();
                boolean advance = call.name.startsWith("FT_Get_");
                int temp = method.maxLocals;
                if (advance) { method.maxLocals++; guard.add(new VarInsnNode(ASTORE, temp)); }
                flags(guard, false);
                if (advance) guard.add(new VarInsnNode(ALOAD, temp));
                witness(guard, node);
                method.instructions.insertBefore(call, guard);
                count++;
            }
        }
        if (count == 0) throw new IllegalStateException("No protected font calls in " + node.name);
        return count;
    }

    private static void flags(InsnList out, boolean wide) {
        out.add(new LdcInsnNode(wide ? (Object) (long) REQUIRED : REQUIRED));
        out.add(new InsnNode(wide ? LOR : IOR));
        out.add(new LdcInsnNode(wide ? (Object) (long) ~FORCE_AUTOHINT : ~FORCE_AUTOHINT));
        out.add(new InsnNode(wide ? LAND : IAND));
    }

    private static void witness(InsnList out, ClassNode node) {
        if (node.fields.stream().noneMatch(f -> f.name.equals(WITNESS)))
            node.fields.add(new FieldNode(ACC_PRIVATE | ACC_STATIC | ACC_VOLATILE | ACC_SYNTHETIC, WITNESS, "Z", null, null));
        LabelNode end = new LabelNode();
        out.add(new FieldInsnNode(GETSTATIC, node.name, WITNESS, "Z"));
        out.add(new JumpInsnNode(IFNE, end));
        out.add(new InsnNode(ICONST_1)); out.add(new FieldInsnNode(PUTSTATIC, node.name, WITNESS, "Z"));
        out.add(new LdcInsnNode("m2sguard.executed." + node.name.replace('/', '.')));
        out.add(new LdcInsnNode("true"));
        out.add(new MethodInsnNode(INVOKESTATIC, "java/lang/System", "setProperty", "(Ljava/lang/String;Ljava/lang/String;)Ljava/lang/String;", false));
        out.add(new InsnNode(POP));
        out.add(new FieldInsnNode(GETSTATIC, "java/lang/System", "err", "Ljava/io/PrintStream;"));
        out.add(new LdcInsnNode("[m2sguard] protected font path executed: " + node.name));
        out.add(new MethodInsnNode(INVOKEVIRTUAL, "java/io/PrintStream", "println", "(Ljava/lang/String;)V", false));
        out.add(end);
    }
}
