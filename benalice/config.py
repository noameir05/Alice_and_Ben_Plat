"""Every number worth tweaking: speeds, timings, difficulty, colours and skies."""

# --- Window ---
SCREEN_WIDTH = 1000
SCREEN_HEIGHT = 650
SCREEN_TITLE = "Ben & Alice - Tag-Team Platformer"
TILE = 48
TILE_SCALE = TILE / 128

# --- Movement ---
PLAYER_SPEED = 5
JUMP_SPEED = 17.5
GRAVITY = 0.8
MAX_FALL_SPEED = 18
CAMERA_LERP = 0.12
COYOTE_TIME = 0.10       # seconds you can still jump after walking off a ledge
JUMP_BUFFER_TIME = 0.12  # seconds a jump press is remembered before landing
JUMP_CUT_SPEED = 6       # releasing jump early caps upward speed to this

# --- Ice & slides ---
ICE_ACCEL = 0.25         # how quickly you speed up on flat ice (lower = more slippery)
ICE_FRICTION = 0.96      # how slowly you glide to a stop (closer to 1 = longer slide)
SLIDE_ACCEL = 0.45       # downhill pull on slopes
SLIDE_BOOST = 0.25       # extra acceleration when holding downhill
SLIDE_BRAKE = 0.30       # gentle braking when holding uphill
SLIDE_MAX_SPEED = 10.0

# --- Platforms ---
CRUMBLE_TIME = 0.65
RESPAWN_TIME = 4.0
MOVING_SPEED = 2.0
MOVING_DIST = TILE * 2.5

# --- Enemies ---
SLIME_STOMP_SCORE = 50
BRUTE_SPEED = 1.3
BRUTE_CHARGE_SPEED = 3.4
BRUTE_SIGHT = 300
BRUTE_SCALE = 0.55
BRUTE_SCORE = 150
BAT_SPEED = 2.4
BAT_RANGE = TILE * 3.5   # horizontal patrol distance from spawn
BAT_BOB_AMP = 18.0
BAT_BOB_SPEED = 3.2
BAT_SCORE = 80

# --- Ben's bow ---
ARROWS_PER_SNOWFLAKE = 1
ARROW_REGEN_TIME = 2.5   # seconds to refill 1 arrow when the quiver is empty
SHOOT_BUFFER_TIME = 0.12
SHOOT_POSE_TIME = 0.22
ARROW_SPEED = 14
ARROW_RANGE = 1000
ARROW_SCALE = 1.25
ARROW_SCORE = 40         # also what Alice's sword scores on small enemies

# --- Alice's sword ---
SWORD_COOLDOWN = 0.38
SWORD_TIME = 0.30
SWORD_ACTIVE = (0.07, 0.22)
SWORD_REACH = 62
SWORD_DAMAGE = 2
SWORD_STUN = 0.25

# --- Animation & impact ---
WALK_FRAME_TIME = 0.06
ENEMY_FRAME_TIME = 0.25
FLAG_FRAME_TIME = 0.30
BANNER_TIME = 2.0
HITSTOP_TIME = 0.05
SHAKE_TIME = 0.14
SHAKE_MAG = 5.0

# --- Difficulty ---
DIFFICULTY_ORDER = ["easy", "normal", "hard"]
DIFFICULTY_TABLE = {
    "easy":   dict(label="Easy",   lives=5, enemy_speed=2.0, ammo=18, cooldown=0.30, brute_hp=3, extra_lives=2),
    "normal": dict(label="Normal", lives=3, enemy_speed=3.0, ammo=10, cooldown=0.45, brute_hp=4, extra_lives=1),
    "hard":   dict(label="Hard",   lives=2, enemy_speed=3.6, ammo=6,  cooldown=0.60, brute_hp=5, extra_lives=1),
}


class Rules:
    """The difficulty currently in play. Import `rules` and read rules.lives, rules.ammo, ..."""

    def __init__(self, key):
        self.apply(key)

    def apply(self, key):
        self.key = key
        for name, value in DIFFICULTY_TABLE[key].items():
            setattr(self, name, value)


rules = Rules("normal")

# --- Interface colours ---
TEXT_COLOR = (226, 240, 255)
UI_CARD = (12, 22, 46, 215)
UI_CARD_HOVER = (22, 40, 74, 235)
UI_CARD_ACTIVE = (28, 62, 108, 245)
UI_CYAN = (104, 214, 255)
UI_GOLD = (255, 222, 108)
UI_AMBER = (255, 185, 115)
UI_MUTED = (158, 188, 218)

# --- Skies: pick one by name in a level file ("sky: glacier") or in the editor ---
SKIES = {
    # Pale-blue moonlit ridge & gentle snow
    "frostfield": dict(tint=(185, 225, 255), bg=(6, 14, 34), stars=(235, 245, 255),
                       horizon=(24, 52, 88), accent=(165, 220, 255), moon=(225, 242, 255)),
    # Teal highlands with jagged basalt spires
    "highlands": dict(tint=(95, 195, 210), bg=(4, 20, 30), stars=(175, 255, 240),
                      horizon=(14, 58, 68), accent=(80, 225, 210), moon=(175, 245, 235)),
    # Deep indigo obsidian pillars & crescent moon
    "obsidian": dict(tint=(95, 100, 175), bg=(8, 6, 22), stars=(210, 205, 255),
                     horizon=(24, 18, 48), accent=(135, 115, 235), moon=(185, 175, 245)),
    # Bright cyan aurora ribbons & ice peaks
    "glacier": dict(tint=(110, 235, 255), bg=(4, 24, 42), stars=(195, 255, 255),
                    horizon=(18, 72, 105), accent=(90, 255, 225), moon=(205, 255, 255)),
    # Violet basalt dusk & floating shards
    "shatter": dict(tint=(165, 115, 225), bg=(18, 10, 34), stars=(240, 205, 255),
                    horizon=(48, 24, 72), accent=(205, 130, 255), moon=(230, 185, 255)),
    # Stormy abyssal blue & golden monoliths
    "throne": dict(tint=(80, 145, 205), bg=(3, 8, 20), stars=(255, 230, 180),
                   horizon=(16, 30, 56), accent=(255, 195, 115), moon=(255, 220, 155)),
}
