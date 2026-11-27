package dev.m2sguard.mixin.binding;
import org.spongepowered.asm.mixin.Mixin;
@Mixin(targets = "org.lwjgl.util.freetype.FreeType", remap = false)
public abstract class FreeTypeMixin {}
