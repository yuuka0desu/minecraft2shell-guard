package dev.m2sguard;

import java.util.List;
import java.util.Set;
import org.objectweb.asm.tree.ClassNode;
import org.spongepowered.asm.mixin.MixinEnvironment;
import org.spongepowered.asm.mixin.extensibility.IMixinConfigPlugin;
import org.spongepowered.asm.mixin.extensibility.IMixinInfo;

public final class GuardPlugin implements IMixinConfigPlugin {
    private boolean binding;
    private static final Set<String> FML_TARGETS = Set.of(
        "com.mojang.blaze3d.font.TrueTypeGlyphProvider",
        "com.mojang.blaze3d.platform.NativeImage");
    @Override public void onLoad(String pkg) {
        binding = pkg.endsWith(".binding");
        System.err.println("[m2sguard] configuring " + (binding ? "Fabric LWJGL" : "Forge/NeoForge Minecraft font")
            + " guard; native hinting disabled. This message alone does not prove activation.");
    }
    @Override public String getRefMapperConfig() { return null; }
    @Override public boolean shouldApplyMixin(String target, String mixin) { return true; }
    @Override public void acceptTargets(Set<String> own, Set<String> other) {
        if (MixinEnvironment.getCurrentEnvironment().getSide() != MixinEnvironment.Side.CLIENT) return;
        Set<String> required = binding ? Set.of("org.lwjgl.util.freetype.FreeType") : FML_TARGETS;
        if (!own.containsAll(required)) throw new IllegalStateException("[m2sguard] Required font targets missing: " + required + "; refusing unprotected startup.");
    }
    @Override public List<String> getMixins() { return null; }
    @Override public void preApply(String name, ClassNode node, String mixin, IMixinInfo info) {}
    @Override public void postApply(String name, ClassNode node, String mixin, IMixinInfo info) {
        try {
            int n = binding ? GuardTransformer.transformBinding(node) : GuardTransformer.transformMinecraft(node);
            System.err.println("[m2sguard] installed " + n + " checked font hooks in " + name);
        } catch (RuntimeException e) {
            throw new IllegalStateException("[m2sguard] Font protection unavailable; refusing unprotected startup: " + name, e);
        }
    }
}
