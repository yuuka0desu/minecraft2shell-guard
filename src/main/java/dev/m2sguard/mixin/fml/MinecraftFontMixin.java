package dev.m2sguard.mixin.fml;
import org.spongepowered.asm.mixin.Mixin;
@Mixin(targets = {"com.mojang.blaze3d.font.TrueTypeGlyphProvider", "com.mojang.blaze3d.platform.NativeImage"}, remap = false)
public abstract class MinecraftFontMixin {}
