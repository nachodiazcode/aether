// Subpixel illustration motion with 2-layer foreground hand/finger compositing over physical depressing keycaps and progressive eyelid blinks.
#include <algorithm>
#include <array>
#include <cmath>
#include <cstdio>
#include <fstream>
#include <iostream>
#include <string_view>
#include <vector>

constexpr int W = 1600, H = 900, FPS = 60, N = 720;
constexpr double PI = 3.14159265358979323846;

double smooth(double u) {
    u = std::clamp(u, 0., 1.);
    return u * u * u * (u * (u * 6 - 15) + 10);
}

double gaussian(double x, double y, double cx, double cy, double rx, double ry) {
    return std::exp(-std::pow((x - cx) / rx, 2) - std::pow((y - cy) / ry, 2));
}

struct FingerBone {
    double kx, ky; // MCP knuckle
    double mx, my; // PIP middle joint
    double tx, ty; // Fingertip pad
    double r_prox, r_mid, r_tip;
};

struct KeycapSpec {
    double cx, cy, rx, ry;
};

// Evaluate 2-segment articulated finger weights for foreground hand layer.
// Because the hand layer is alpha-composited via hand_alpha(sx, sy), the distal field extends
// 7px past T with zero axial gradient across the fingertip so the fingertip never buckles or squishes.
void eval_finger_2seg(double x, double y, const FingerBone& fb, double& w_prox, double& w_dist) {
    // Segment 1: K -> M
    const double dx1 = fb.mx - fb.kx, dy1 = fb.my - fb.ky;
    const double L1 = std::hypot(dx1, dy1);
    const double ux1 = dx1 / L1, uy1 = dy1 / L1;
    const double px1 = x - fb.kx, py1 = y - fb.ky;
    const double s1 = px1 * ux1 + py1 * uy1;
    const double sc1 = std::clamp(s1, 0., L1);
    const double u1 = sc1 / L1;
    const double d_perp1 = std::abs(-px1 * uy1 + py1 * ux1);
    const double d_para1 = (s1 < 0.) ? -s1 : (s1 > L1 ? s1 - L1 : 0.);
    const double r1 = fb.r_prox * (1. - u1) + fb.r_mid * u1;
    const double g1 = std::exp(-std::pow(d_perp1 / r1, 2.6) - std::pow(d_para1 / (r1 * 0.95), 2.4));

    // Segment 2: M -> T (with uniform plateau extending 6.5px past T so displaced fingertips stay 100% rigid)
    const double dx2 = fb.tx - fb.mx, dy2 = fb.ty - fb.my;
    const double L2 = std::hypot(dx2, dy2);
    const double ux2 = dx2 / L2, uy2 = dy2 / L2;
    const double px2 = x - fb.mx, py2 = y - fb.my;
    const double s2 = px2 * ux2 + py2 * uy2;
    const double L2_ext = L2 + 6.5;
    const double sc2 = std::clamp(s2, 0., L2);
    const double u2 = sc2 / L2;
    const double d_perp2 = std::abs(-px2 * uy2 + py2 * ux2);
    const double d_para2 = (s2 < 0.) ? -s2 : (s2 > L2_ext ? (s2 - L2_ext) : 0.);
    const double r2 = fb.r_mid * (1. - u2) + fb.r_tip * u2;
    const double g2 = std::exp(-std::pow(d_perp2 / r2, 2.6) - std::pow(d_para2 / 3.5, 2.4));

    const double prox1 = g1 * smooth((s1 + 2.5) / (L1 + 2.5)) * (0.22 + 0.58 * u1);
    const double prox2 = g2 * (0.78 + 0.22 * u2);
    w_prox = std::max(prox1, prox2);
    w_dist = g2 * smooth((s2 + 2.0) / (L2 * 0.72));
}

// Flat-top super-Gaussian plateau for an individual laptop keycap aligned with keyboard perspective
double eval_keycap(double x, double y, const KeycapSpec& kc) {
    constexpr double ca = 0.978, sa = 0.208; // ~12 deg keyboard perspective slant
    const double dx = x - kc.cx, dy = y - kc.cy;
    const double ux = (dx * ca + dy * sa) / kc.rx;
    const double uy = (-dx * sa + dy * ca) / kc.ry;
    const double q = ux * ux + uy * uy;
    return std::exp(-std::pow(q, 1.85));
}

double protect_hand_region(double x, double y) {
    // 1. Protect laptop screen bezel on the left: at y=630 x=561, at y=740 x=589
    const double x_scr = 561.0 + (y - 630.0) * 0.255;
    const double w_scr = smooth((x - (x_scr + 1.5)) / 2.5);

    // 2. Protect blurred cafe chairs in the background above the upper contour of hands & sleeves
    double y_top = 615.0;
    if (x <= 631.0) {
        y_top = 646.0 + std::max(0.0, (631.0 - x) * 0.30);
    } else if (x <= 652.0) {
        y_top = 646.0 + (x - 631.0) * 0.58;
    } else if (x <= 680.0) {
        y_top = 657.0;
    } else if (x <= 696.0) {
        y_top = 657.0 + (x - 680.0) * 0.62;
    } else if (x <= 720.0) {
        y_top = 667.0 - (x - 696.0) * 0.70;
    } else if (x <= 754.0) {
        y_top = 650.0 - (x - 720.0) * 0.15;
    }
    const double w_top = smooth((y - (y_top - 1.5)) / 3.0);

    // 3. Protect bottom keyboard chassis & palmrest/touchpad below right wrist
    double y_bot = 740.0;
    if (x >= 662.0 && x < 690.0) {
        const double t = smooth((x - 662.0) / 28.0);
        y_bot = 740.0 * (1.0 - t) + 712.0 * t;
    } else if (x >= 690.0) {
        y_bot = 712.0 + (x - 690.0) * 0.22;
    }
    const double w_bot = 1.0 - smooth((y - y_bot) / 3.2);

    // 4. Protect sunlit table gap between left and right index fingers
    const double gap_sun = gaussian(x, y, 615.0, 691.2, 6.2, 4.4);
    return w_scr * w_top * w_bot * (1.0 - 0.96 * gap_sun);
}

// Foreground Fields (0..18):
// 0..5:   6 finger proximal flexion weights (knuckle K -> PIP M -> tip T)
// 6..11:  6 finger distal curl/strike weights (PIP M -> tip T)
// 12:     left hand dorsum/wrist
// 13:     right hand dorsum/wrist
// 14:     forearms/sleeves
// 15:     shoulders/breathing
// 16:     window leaves sway
// 17:     smile corner
// 18:     lip line
// 19:     head reading nod
constexpr int FG_COUNT = 20;
constexpr int KEY_COUNT = 6;

struct PixelField {
    int index, x, y;
    bool in_hand_box;
    std::array<float, FG_COUNT> w_fg;
    std::array<float, KEY_COUNT> w_key;
};

struct Tap {
    double at;
    int finger;
    double strength;
};

// Expressive 6-finger typing phrases with natural alternation, rolling bigrams, and thinking pauses
const Tap taps[] = {
    // Phrase 1 (0.18s - 2.62s)
    {.20, 2, .96}, {.33, 3, 1.0}, {.46, 1, .90}, {.59, 4, .96}, {.72, 2, .92}, {.86, 5, .88},
    {1.00, 0, .84}, {1.14, 3, 1.0}, {1.27, 4, .94}, {1.41, 1, .90}, {1.55, 2, .96}, {1.68, 3, .92},
    {1.82, 5, .88}, {1.96, 1, .92}, {2.10, 4, .98}, {2.24, 2, .90}, {2.39, 3, .95}, {2.53, 4, .86},
    // Phrase 2 (3.08s - 5.46s)
    {3.10, 3, .96}, {3.23, 1, .92}, {3.36, 4, 1.0}, {3.50, 2, .90}, {3.64, 5, .88}, {3.78, 0, .85},
    {3.92, 3, .98}, {4.05, 2, .94}, {4.19, 4, 1.0}, {4.33, 1, .90}, {4.47, 5, .90}, {4.61, 3, .96},
    {4.75, 2, .92}, {4.89, 4, .95}, {5.03, 1, .88}, {5.18, 3, .94}, {5.33, 2, .86},
    // Phrase 3 (6.10s - 8.50s)
    {6.14, 2, .94}, {6.27, 3, 1.0}, {6.41, 1, .90}, {6.55, 4, .96}, {6.69, 0, .84}, {6.83, 5, .90},
    {6.97, 3, .98}, {7.11, 2, .92}, {7.25, 4, .96}, {7.39, 1, .90}, {7.53, 3, 1.0}, {7.67, 5, .88},
    {7.81, 2, .94}, {7.95, 4, .92}, {8.10, 1, .88}, {8.25, 3, .95}, {8.40, 4, .86},
    // Phrase 4 (9.08s - 11.24s)
    {9.12, 1, .92}, {9.25, 3, .98}, {9.39, 2, .94}, {9.53, 4, 1.0}, {9.67, 0, .86}, {9.81, 5, .90},
    {9.95, 3, .96}, {10.09, 1, .92}, {10.23, 4, .96}, {10.37, 2, .94}, {10.51, 5, .88},
    {10.65, 3, .96}, {10.79, 4, .92}, {10.94, 2, .90}, {11.09, 3, .86}
};

struct Blink {
    double at;
    double dur;
    double peak;
};

const Blink blinks[] = {
    {1.82, 0.21, 1.0},
    {5.12, 0.19, 1.0},
    {5.44, 0.22, 1.0},
    {8.56, 0.28, 1.0},
    {10.76, 0.21, 1.0},
};

template <class T>
std::vector<T> readFile(const char* path, size_t size) {
    std::vector<T> v(size);
    std::ifstream in(path, std::ios::binary);
    in.read(reinterpret_cast<char*>(v.data()), size * sizeof(T));
    if (!in || size_t(in.gcount()) != size * sizeof(T)) {
        std::cerr << "Invalid raw input\n";
        std::exit(2);
    }
    return v;
}

int main(int argc, char** argv) {
    const bool expressive = argc == 4 && std::string_view(argv[3]) == "--expressive";
    const bool hq8 = argc == 4 && std::string_view(argv[3]) == "--hq8";
    if (argc != 3 && !expressive && !hq8) return 2;
    const int total_frames = hq8 ? (8 * FPS) : N;
    auto base = readFile<unsigned char>(argv[1], W * H * 3);
    auto blink = readFile<unsigned char>(argv[2], W * H * 4);
    auto out = base;

    // 1. Build surgical foreground hand/finger alpha mask (hand_alpha) and clean keyboard background plate (bg_plate)
    std::vector<float> skin_core(W * H, 0.0f);
    std::vector<float> hand_alpha(W * H, 0.0f);
    for (int y = 612; y <= 744; y++) {
        for (int x = 552; x <= 862; x++) {
            const double guard = protect_hand_region(x, y);
            if (guard <= 0.001) continue;
            const int idx = (y * W + x) * 3;
            const int r = base[idx], g = base[idx + 1], b = base[idx + 2];
            const double rb = double(r - b);
            const double rg = double(r - g);
            // Exclude sunlit table yellow patch at (608..622, 686..696) where G >= 188
            if (x >= 607 && x <= 622 && y >= 686 && y <= 696 && g >= 188) continue;
            const double w_peach = smooth((rb - 50.0) / 18.0) * smooth((rg - 34.0) / 16.0) * smooth((r - 112.0) / 25.0);
            const double w_sleeve = smooth((x - 695.0) / 15.0) * smooth((rb - 32.0) / 16.0) * smooth((r - 108.0) / 25.0);
            skin_core[y * W + x] = float(guard * std::max(w_peach, w_sleeve));
        }
    }
    // Dilate skin_core by 1.85px to capture the dark brown ink outline around each finger and hand
    for (int y = 614; y <= 742; y++) {
        for (int x = 554; x <= 860; x++) {
            const double guard = protect_hand_region(x, y);
            if (guard <= 0.001) continue;
            double m = skin_core[y * W + x];
            for (int dy = -2; dy <= 2; dy++) {
                for (int dx = -2; dx <= 2; dx++) {
                    const double d = std::hypot(dx, dy);
                    if (d <= 2.15) {
                        const double w = std::clamp(1.0 - std::max(0.0, d - 1.15) / 1.0, 0.0, 1.0);
                        m = std::max(m, double(skin_core[(y + dy) * W + (x + dx)]) * w);
                    }
                }
            }
            hand_alpha[y * W + x] = float( std::clamp(m * guard, 0.0, 1.0) );
        }
    }

    // Build inpainted keyboard/background plate underneath the fingertips/hands so lifted or shifted fingers reveal clean deck
    auto bg_plate = base;
    for (int y = 640; y <= 740; y++) {
        for (int x = 558; x <= 855; x++) {
            const float a = hand_alpha[y * W + x];
            if (a < 0.04f) continue;
            double sr = 0., sg = 0., sb = 0., sw = 0.;
            // Search outward for nearest non-hand keyboard/background pixels (favoring downward/lateral keyboard deck)
            for (int r_step = 1; r_step <= 18; r_step++) {
                constexpr int dirs[8][2] = {{-1, 0}, {1, 0}, {0, 1}, {-1, 1}, {1, 1}, {0, -1}, {-1, -1}, {1, -1}};
                for (int d = 0; d < 8; d++) {
                    // For lower fingers over the keyboard (y >= 682), prefer lateral/downward keyboard samples over upward samples
                    if (y >= 682 && dirs[d][1] < 0) continue;
                    const int nx = std::clamp(x + dirs[d][0] * r_step, 555, 858);
                    const int ny = std::clamp(y + dirs[d][1] * r_step, 615, 742);
                    const float na = hand_alpha[ny * W + nx];
                    if (na < 0.08f) {
                        const double w = (1.0 - na) / (r_step * r_step);
                        const int nidx = (ny * W + nx) * 3;
                        sr += w * base[nidx];
                        sg += w * base[nidx + 1];
                        sb += w * base[nidx + 2];
                        sw += w;
                    }
                }
                if (sw > 0.25) break;
            }
            if (sw > 1e-5) {
                const int idx = (y * W + x) * 3;
                bg_plate[idx] = std::clamp(int(std::lround(sr / sw)), 0, 255);
                bg_plate[idx + 1] = std::clamp(int(std::lround(sg / sw)), 0, 255);
                bg_plate[idx + 2] = std::clamp(int(std::lround(sb / sw)), 0, 255);
            }
        }
    }

    // Anatomically matched 2-segment finger bones (K -> M -> T) in 1600x900 space
    const FingerBone fingers[6] = {
        {588.0, 657.0, 579.0, 668.0, 575.0, 680.0, 4.1, 3.7, 3.4}, // 0: Left outer finger
        {605.0, 655.0, 590.0, 672.0, 584.0, 695.0, 5.1, 4.6, 4.2}, // 1: Left middle finger
        {631.0, 650.0, 608.0, 672.0, 598.0, 706.0, 5.7, 5.0, 4.5}, // 2: Left index finger
        {650.0, 672.0, 628.0, 692.0, 618.0, 720.0, 5.5, 4.8, 4.3}, // 3: Right index finger
        {674.0, 667.0, 643.0, 693.0, 630.0, 723.0, 5.8, 5.0, 4.5}, // 4: Right middle finger
        {686.0, 682.0, 663.0, 701.0, 648.0, 728.0, 6.0, 5.1, 4.6}, // 5: Right ring/pinky finger
    };

    // Individual physical keycaps directly beneath each of the 6 fingertips
    const KeycapSpec keycaps[6] = {
        {577.0, 686.5, 5.5, 2.5}, // Keycap 0
        {586.0, 701.5, 6.8, 2.9}, // Keycap 1
        {598.5, 711.5, 7.5, 3.1}, // Keycap 2
        {616.5, 725.0, 7.8, 3.2}, // Keycap 3
        {631.0, 729.0, 7.8, 3.2}, // Keycap 4
        {649.0, 734.0, 8.2, 3.3}, // Keycap 5
    };

    std::vector<PixelField> fields;
    fields.reserve(320000);
    for (int y = 0; y < H; y++) {
        for (int x = 0; x < W; x++) {
            PixelField f{};
            f.index = (y * W + x) * 3;
            f.x = x;
            f.y = y;
            f.in_hand_box = false;
            double total = 0;
            if (x >= 555 && x <= 860 && y >= 615 && y <= 742) {
                const double guard = protect_hand_region(x, y);
                if (guard > 0.001) {
                    f.in_hand_box = true;
                    std::array<double, 6> wp{}, wd{};
                    double sum_f = 0.0;
                    for (int j = 0; j < 6; j++) {
                        eval_finger_2seg(x, y, fingers[j], wp[j], wd[j]);
                        sum_f += wp[j];
                    }
                    for (int j = 0; j < 6; j++) {
                        const double own = (sum_f > 1e-5) ? (wp[j] / sum_f) : 0.0;
                        const double sharp = own * own * (3.0 - 2.0 * own);
                        f.w_fg[j] = float(guard * wp[j] * (0.20 + 0.80 * sharp));
                        f.w_fg[6 + j] = float(guard * wd[j] * (0.15 + 0.85 * sharp));
                        total += f.w_fg[j] + f.w_fg[6 + j];
                    }
                    for (int j = 0; j < 6; j++) {
                        f.w_key[j] = float(guard * eval_keycap(x, y, keycaps[j]));
                        total += f.w_key[j];
                    }
                    f.w_fg[12] = float(guard * gaussian(x, y, 634, 656, 34, 18));
                    f.w_fg[13] = float(guard * gaussian(x, y, 716, 684, 54, 21));
                    f.w_fg[14] = float(guard * (gaussian(x, y, 760, 648, 52, 26) + gaussian(x, y, 808, 700, 50, 24)));
                    total += f.w_fg[12] + f.w_fg[13] + f.w_fg[14];
                }
            }
            // Calm breathing in shoulders/scarf
            f.w_fg[15] = float(gaussian(x, y, 985, 635, 115, 105) * smooth((y - 485) / 90.));
            // Window plants gentle breeze
            f.w_fg[16] = float(gaussian(x, y, 115, 215, 105, 190));
            total += f.w_fg[15] + f.w_fg[16];
            if (expressive) {
                const double u = x - 806;
                const double lipLine = 455.7 - .026 * u * u;
                f.w_fg[17] = float(gaussian(x, y, 821, 449, 7.5, 6.2));
                f.w_fg[18] = float(-std::tanh((y - lipLine) / 2.0) * gaussian(x, y, 813, 453, 8.2, 4.2));
                f.w_fg[19] = float(gaussian(x, y, 835, 390, 95, 95) * (1.0 - smooth((y - 475) / 35.)));
                for (int j = 17; j < FG_COUNT; j++) total += std::abs(f.w_fg[j]);
            }
            if (total > .0002) fields.push_back(f);
        }
    }

    auto sample_rgb = [&](const std::vector<unsigned char>& img, double x, double y, double rgb[3]) {
        const double cx = std::clamp(x, 0., double(W - 1.001));
        const double cy = std::clamp(y, 0., double(H - 1.001));
        const int x0 = int(cx), y0 = int(cy);
        const double fx = cx - x0, fy = cy - y0;
        const int a = (y0 * W + x0) * 3, b = a + 3, c = a + W * 3, d = c + 3;
        for (int ch = 0; ch < 3; ch++) {
            rgb[ch] = (1.0 - fy) * ((1.0 - fx) * img[a + ch] + fx * img[b + ch]) +
                      fy * ((1.0 - fx) * img[c + ch] + fx * img[d + ch]);
        }
    };

    auto sample_alpha = [&](double x, double y) -> double {
        const double cx = std::clamp(x, 0., double(W - 1.001));
        const double cy = std::clamp(y, 0., double(H - 1.001));
        const int x0 = int(cx), y0 = int(cy);
        const double fx = cx - x0, fy = cy - y0;
        const int a = y0 * W + x0, b = a + 1, c = a + W, d = c + 1;
        return (1.0 - fy) * ((1.0 - fx) * hand_alpha[a] + fx * hand_alpha[b]) +
               fy * ((1.0 - fx) * hand_alpha[c] + fx * hand_alpha[d]);
    };

    auto sample_closed_eye = [&](double x, double y, double& r, double& g, double& b) {
        const int ix = std::clamp(int(x), 0, W - 2);
        const int iy = std::clamp(int(y), 0, H - 2);
        const double fx = x - ix, fy = y - iy;
        auto get_px = [&](int px, int py, int ch) {
            const int idx3 = (py * W + px) * 3;
            const int idx4 = (py * W + px) * 4;
            const double a = blink[idx4 + 3] / 255.0;
            return (1.0 - a) * out[idx3 + ch] + a * blink[idx4 + ch];
        };
        double rgb[3];
        for (int ch = 0; ch < 3; ch++) {
            const double c00 = get_px(ix, iy, ch), c10 = get_px(ix + 1, iy, ch);
            const double c01 = get_px(ix, iy + 1, ch), c11 = get_px(ix + 1, iy + 1, ch);
            rgb[ch] = (1.0 - fy) * ((1.0 - fx) * c00 + fx * c10) + fy * ((1.0 - fx) * c01 + fx * c11);
        }
        r = rgb[0];
        g = rgb[1];
        b = rgb[2];
    };

    for (int frame = 0; frame < total_frames; frame++) {
        const double t = double(frame) / FPS;
        std::array<double, FG_COUNT> dx_fg{}, dy_fg{};
        std::array<double, KEY_COUNT> dx_key{}, dy_key{}, key_contact{};
        const double scale = (expressive || hq8) ? 1.0 : 0.75;

        for (const auto& tap : taps) {
            if (hq8 && tap.at > 7.55) continue;
            const double u = (t - tap.at) / .21;
            // Pre-strike finger lift anticipation (cleanly reveals inpainted keyboard underneath)
            if (u >= -.34 && u < 0.) {
                const double lift = std::sin(PI * (u + .34) / .34);
                const double amt = 1.15 * scale * tap.strength * lift * lift;
                dy_fg[tap.finger] += 0.55 * amt;
                dy_fg[6 + tap.finger] += 0.65 * amt;
                dx_fg[tap.finger] -= 0.18 * amt;
            }
            // Crisp 2-joint articulated keystroke downstroke, tactile keycap bottom-out, and release
            if (u >= 0. && u <= 1.) {
                const double press = u < .26 ? smooth(u / .26) : u < .44 ? 1.0 : 1.0 - smooth((u - .44) / .56);
                const double contact = smooth((press - 0.18) / 0.82);
                key_contact[tap.finger] = std::max(key_contact[tap.finger], contact * tap.strength);

                // Proximal phalanx flexion from knuckle
                const double prox_down = 2.05 * scale * tap.strength * press;
                dy_fg[tap.finger] -= prox_down;
                dx_fg[tap.finger] += 0.34 * prox_down;

                // Distal phalanx curl + vertical keystroke strike
                const double dist_down = 2.55 * scale * tap.strength * press;
                dy_fg[6 + tap.finger] -= dist_down;
                dx_fg[6 + tap.finger] += 0.25 * dist_down;

                // Physical keycap depression on the keyboard plate
                const double k_down = 1.85 * scale * tap.strength * contact;
                dy_key[tap.finger] -= k_down;
                dx_key[tap.finger] += 0.20 * k_down;

                // Subtle wrist & forearm impulse accompanying the finger stroke
                const int wrist = tap.finger < 3 ? 12 : 13;
                dy_fg[wrist] -= 0.72 * scale * tap.strength * press;
                dx_fg[wrist] += 0.22 * scale * tap.strength * press;
                dy_fg[14] -= 0.32 * scale * tap.strength * press;
            }
        }

        // Smooth lateral wrist carriage along the home row
        const double p1 = hq8 ? 4.0 : 4.0;
        const double p2 = hq8 ? 8.0 : 6.0;
        const double p3 = hq8 ? 8.0 : 12.0;
        const double carriage = std::sin(2 * PI * t / p1) * 0.55 + std::sin(2 * PI * t / p2) * 0.35;
        dx_fg[12] += 0.90 * scale * carriage;
        dx_fg[13] -= 0.95 * scale * carriage;
        dx_fg[14] -= 0.48 * scale * carriage;

        // Calm breathing and window leaves sway
        dy_fg[15] = .75 * std::sin(2 * PI * t / p2);
        dx_fg[16] = .65 * std::sin(2 * PI * t / p3);

        if (expressive) {
            dy_fg[19] = -0.85 * std::sin(2 * PI * t / 6.0) - 0.45 * std::sin(2 * PI * t / 12.0);
            dx_fg[19] = 0.40 * std::sin(2 * PI * t / 12.0);
            const double breaths[][3] = {{2.62, .56, .85}, {5.52, .64, 1.0}, {8.55, .56, .90}, {11.25, .52, .80}};
            for (const auto& breath : breaths) {
                const double u = (t - breath[0]) / breath[1];
                if (u <= 0 || u >= 1) continue;
                const double arc = std::sin(PI * u);
                const double expression = breath[2] * arc * arc;
                dy_fg[17] += .82 * expression;
                dx_fg[17] -= .28 * expression;
                dy_fg[18] += 1.05 * expression;
            }
        }

        out = base;
        for (const auto& f : fields) {
            double sx_fg = f.x, sy_fg = f.y;
            for (int j = 0; j < FG_COUNT; j++) {
                sx_fg += f.w_fg[j] * dx_fg[j];
                sy_fg += f.w_fg[j] * dy_fg[j];
            }

            if (!f.in_hand_box) {
                double fg_rgb[3];
                sample_rgb(base, sx_fg, sy_fg, fg_rgb);
                for (int ch = 0; ch < 3; ch++) {
                    out[f.index + ch] = std::clamp(int(std::lround(fg_rgb[ch])), 0, 255);
                }
                continue;
            }

            // Inside hand/keyboard box: composite Foreground Hand Layer over Depressing Keyboard Layer
            double sx_bg = f.x, sy_bg = f.y;
            double shade_bg = 1.0;
            for (int j = 0; j < KEY_COUNT; j++) {
                sx_bg += f.w_key[j] * dx_key[j];
                sy_bg += f.w_key[j] * dy_key[j];
                const double kc = key_contact[j] * f.w_key[j];
                if (kc > 0.01) {
                    shade_bg *= (1.0 - 0.16 * kc);
                }
            }
            double bg_rgb[3], fg_rgb[3];
            sample_rgb(bg_plate, sx_bg, sy_bg, bg_rgb);
            sample_rgb(base, sx_fg, sy_fg, fg_rgb);
            const double a_fg = sample_alpha(sx_fg, sy_fg);

            // If pixel was originally non-hand and is not covered by displaced hand, preserve crisp base keyboard
            const double a_rest = hand_alpha[f.y * W + f.x];
            double key_active = 0.0;
            for (int j = 0; j < KEY_COUNT; j++) {
                key_active = std::max(key_active, double(f.w_key[j]) * std::abs(dy_key[j]));
            }
            if (a_rest < 0.02 && a_fg < 0.02 && key_active < 0.01) {
                continue;
            }

            for (int ch = 0; ch < 3; ch++) {
                const double bg_c = bg_rgb[ch] * shade_bg;
                const double val = (1.0 - a_fg) * bg_c + a_fg * fg_rgb[ch];
                out[f.index + ch] = std::clamp(int(std::lround(val)), 0, 255);
            }
        }

        // Progressive upper-eyelid sweep blink (no ghost iris, both eyes)
        const Blink hq8_blinks[] = {{2.74, 0.21, 1.0}, {6.20, 0.21, 1.0}};
        double closure = 0.0;
        const Blink* active_blinks = hq8 ? hq8_blinks : blinks;
        const size_t blink_count = hq8 ? 2 : (sizeof(blinks) / sizeof(blinks[0]));
        for (size_t bi = 0; bi < blink_count; bi++) {
            const auto& b = active_blinks[bi];
            const double u = (t - b.at) / b.dur;
            if (u >= 0. && u < 1.) {
                const double c = u < .28 ? smooth(u / .28) : u < .46 ? 1.0 : 1.0 - smooth((u - .46) / .54);
                closure = std::max(closure, c * b.peak);
            }
        }
        if (closure > 0.001) {
            const double shift_head_x = expressive ? dx_fg[19] : 0.0;
            const double shift_head_y = expressive ? dy_fg[19] : 0.0;
            for (int y = 370; y < 432; y++) {
                for (int x = 746; x < 846; x++) {
                    const int sx_i = std::clamp(int(std::lround(x + shift_head_x)), 0, W - 1);
                    const int sy_i = std::clamp(int(std::lround(y + shift_head_y)), 0, H - 1);
                    const int b_idx = (sy_i * W + sx_i) * 4;
                    if (blink[b_idx + 3] == 0) continue;
                    const double mask_a = blink[b_idx + 3] / 255.0;
                    double y_top, y_bot, cr, cg, cb;
                    if (sx_i >= 783) {
                        const double u = (sx_i - 807.0) / 20.0;
                        y_top = 384.0 + 2.0 * u + 3.5 * u * u;
                        y_bot = 410.5 - 3.5 * u - 3.0 * u * u;
                        const double span = std::max(6.0, y_bot - y_top);
                        const double shift_y = (1.0 - closure) * span * 0.85;
                        sample_closed_eye(sx_i, sy_i + shift_y, cr, cg, cb);
                        const double above_top = smooth((y_top + 1.0 - sy_i) / 3.0);
                        cr = (1.0 - above_top) * cr + above_top * blink[b_idx];
                        cg = (1.0 - above_top) * cg + above_top * blink[b_idx + 1];
                        cb = (1.0 - above_top) * cb + above_top * blink[b_idx + 2];
                    } else {
                        const double u = (sx_i - 766.0) / 10.0;
                        y_top = 392.0 + 7.5 * u;
                        y_bot = 416.5 + 3.0 * u;
                        const double span = std::max(6.0, y_bot - y_top);
                        const double shift = (1.0 - closure) * span * 0.80;
                        sample_closed_eye(sx_i - 0.25 * shift, sy_i + 0.85 * shift, cr, cg, cb);
                        const double above_top = smooth((y_top + 1.0 - sy_i) / 3.0);
                        cr = (1.0 - above_top) * cr + above_top * blink[b_idx];
                        cg = (1.0 - above_top) * cg + above_top * blink[b_idx + 1];
                        cb = (1.0 - above_top) * cb + above_top * blink[b_idx + 2];
                    }
                    const double span = std::max(6.0, y_bot - y_top);
                    const double y_lid = y_top + closure * span;
                    const double lid_cover = 1.0 - smooth((sy_i - (y_lid + 1.5)) / 2.5);
                    const double full_close = smooth((closure - 0.68) / 0.32);
                    const double rr = (1.0 - full_close) * cr + full_close * blink[b_idx];
                    const double gg = (1.0 - full_close) * cg + full_close * blink[b_idx + 1];
                    const double bb = (1.0 - full_close) * cb + full_close * blink[b_idx + 2];
                    const double eff_a = mask_a * std::max(lid_cover * smooth(closure / 0.12), full_close);
                    if (eff_a > 0.001) {
                        const int out_idx = (y * W + x) * 3;
                        out[out_idx] = std::clamp(int(std::lround((1.0 - eff_a) * out[out_idx] + eff_a * rr)), 0, 255);
                        out[out_idx + 1] = std::clamp(int(std::lround((1.0 - eff_a) * out[out_idx + 1] + eff_a * gg)), 0, 255);
                        out[out_idx + 2] = std::clamp(int(std::lround((1.0 - eff_a) * out[out_idx + 2] + eff_a * bb)), 0, 255);
                    }
                }
            }
        }

        if (std::fwrite(out.data(), 1, out.size(), stdout) != out.size()) return 3;
        if (frame % 120 == 0) std::cerr << "Scene frame " << frame << "/720\n";
    }
    return std::fflush(stdout) == 0 ? 0 : 3;
}
