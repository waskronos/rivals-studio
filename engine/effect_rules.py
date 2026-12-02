"""Class-based inspection rules. Classification never grants permission to modify an asset."""
import re

CLASS_CATEGORIES = {
    "niagara": {"NiagaraSystem", "NiagaraEmitter", "NiagaraScript", "NiagaraParameterCollection"},
    "particles": {"ParticleSystem", "ParticleEmitter", "ParticleLODLevel"},
    "audio_event": {"AkAudioEvent", "SoundCue", "SoundWave", "MetaSoundSource", "SoundBase"},
    "wwise_bank": {"AkAudioBank", "AkInitBank", "AkSoundBank", "WwiseSoundBank"},
    "wwise_media": {"AkMediaAsset", "AkLocalizedMediaAsset", "WwiseMedia"},
    "mesh": {"SkeletalMesh", "StaticMesh", "Skeleton", "PhysicsAsset", "MorphTarget"},
    "material": {"Material", "MaterialInstance", "MaterialInstanceConstant", "MaterialFunction"},
    "texture": {"Texture", "Texture2D", "TextureCube", "TextureRenderTarget2D"},
    "animation": {"AnimSequence", "AnimMontage", "AnimBlueprint", "AnimBlueprintGeneratedClass", "BlendSpace", "PoseAsset"},
    "presentation": {"LevelSequence", "MovieScene", "CameraAnim"},
}
SENSITIVE = re.compile(r"footstep|foot_step|hitmarker|hit_marker|hitreact|hit_react|damage|telegraph|ability|ultimate|cooldown|projectile|collision|impact|targeting|warning|enemy|reload|muzzle|gunshot|shot_fired|health", re.I)
MVP = re.compile(r"(?:^|[/_.\s-])mvp(?:$|[/_.\s-])|victory[_\s-]*(?:pose|animation|sequence|screen)", re.I)
PRESENTATION = re.compile(r"lobby|costume|cosmetic|outfit|showcase|inspect", re.I)

def categories(classes):
    found = set()
    for cls in classes:
        name = re.split(r"[./']", cls)[-1] if not cls.endswith("'") else cls.rstrip("'").split(".")[-1]
        for category, names in CLASS_CATEGORIES.items():
            if name in names or (category == "niagara" and name.startswith("Niagara")):
                found.add(category)
    return sorted(found) or ["unknown"]

def assess(name, classes=()):
    text = name + " " + " ".join(classes)
    if MVP.search(text):
        return "excluded_mvp", ["MVP/presentation animation is excluded from the requested scope"]
    hits = sorted(set(m.group(0).lower() for m in SENSITIVE.finditer(text)))
    if hits:
        return "gameplay_sensitive", ["Potential competitive cue: " + ", ".join(hits)]
    if PRESENTATION.search(text):
        return "cosmetic_candidate", ["Presentation/cosmetic context is a naming hint, not proof of exclusive cosmetic use"]
    return "review_required", ["Class and file presence do not establish cosmetic-only use or ownership"]

def contexts(name):
    return [kind for kind, pattern in [
        ("weapon", r"weapons?|muzzle|gun|rifle|stick_[lr]"),
        ("accessory", r"accessor|hair|cape|backpack|equip|attachment"),
        ("lobby", r"lobby|showcase|presentation"),
    ] if re.search(pattern, name, re.I)]
