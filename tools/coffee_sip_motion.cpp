// Expressive coffee cutaway motion: cup lift & tilt, savoring eye closure, blinks, and curling steam.
#include <algorithm>
#include <cmath>
#include <cstdio>
#include <fstream>
#include <iostream>
#include <vector>

constexpr int width = 1600;
constexpr int height = 900;
constexpr int fps = 60;
constexpr double pi = 3.14159265358979323846;

double ease(double u) {
    u = std::clamp(u, 0.0, 1.0);
    return u * u * u * (10.0 + u * (-15.0 + 6.0 * u));
}

double gaussian(double x, double y, double cx, double cy, double rx, double ry) {
    return std::exp(-std::pow((x - cx) / rx, 2) - std::pow((y - cy) / ry, 2));
}

struct PixelWeight {
    int x, y;
    float w_hc, w_head, w_chin, w_chest, w_smile, w_lh;
};

void sample_rgb(const std::vector<unsigned char>& img, double x, double y, double& r, double& g, double& b) {
    x = std::clamp(x, 0.0, width - 1.001);
    y = std::clamp(y, 0.0, height - 1.001);
    const int ix = int(x), iy = int(y);
    const double fx = x - ix, fy = y - iy;
    const int a = (iy * width + ix) * 3;
    const int c = a + width * 3;
    r = (1.0 - fy) * ((1.0 - fx) * img[a] + fx * img[a + 3]) + fy * ((1.0 - fx) * img[c] + fx * img[c + 3]);
    g = (1.0 - fy) * ((1.0 - fx) * img[a + 1] + fx * img[a + 4]) + fy * ((1.0 - fx) * img[c + 1] + fx * img[c + 4]);
    b = (1.0 - fy) * ((1.0 - fx) * img[a + 2] + fx * img[a + 5]) + fy * ((1.0 - fx) * img[c + 2] + fx * img[c + 5]);
}

int main(int argc, char** argv) {
    if (argc != 3 && argc != 7) return 2;
    const double cx = (argc == 7) ? std::stod(argv[3]) : 748.0;
    const double cy = (argc == 7) ? std::stod(argv[4]) : 416.0;
    const double rx = (argc == 7) ? std::stod(argv[5]) : 96.0;
    const double ry = (argc == 7) ? std::stod(argv[6]) : 64.0;
    if (rx <= 0 || ry <= 0) return 2;

    std::vector<unsigned char> source(width * height * 3);
    std::vector<unsigned char> closed_eye(width * height * 3);
    {
        std::ifstream in1(argv[1], std::ios::binary);
        in1.read(reinterpret_cast<char*>(source.data()), source.size());
        if (!in1) return 2;
        std::ifstream in2(argv[2], std::ios::binary);
        in2.read(reinterpret_cast<char*>(closed_eye.data()), closed_eye.size());
        if (!in2) return 2;
    }

    std::vector<PixelWeight> region;
    region.reserve(350000);
    for (int y = 180; y < 720; ++y) {
        for (int x = 560; x < 1080; ++x) {
            const double d_cup = std::hypot((x - cx) / rx, (y - cy) / ry);
            const double d_arm = std::hypot((x - 658.0) / 82.0, (y - 535.0) / 120.0);
            const double w1 = 1.0 - ease((d_cup - 0.52) / 0.48);
            const double w2 = 1.0 - ease((d_arm - 0.48) / 0.52);
            const double w_union = 1.0 - (1.0 - w1) * (1.0 - w2);
            const double face_guard = 1.0 - ease((x - 785.0) / 35.0) * (1.0 - ease((y - (358.0 + (x - 785.0) * 0.42)) / 24.0));
            const double scarf_guard = 1.0 - ease((x - 835.0) / 32.0) * ease((y - 385.0) / 35.0);
            const float w_hc = float(w_union * face_guard * scarf_guard);
            const float w_head = float(gaussian(x, y, 865.0, 290.0, 110.0, 105.0) * (1.0 - 0.85 * w_hc));
            const float w_chin = float(gaussian(x, y, 855.0, 398.0, 18.0, 14.0) * (1.0 - w_hc));
            const float w_chest = float(gaussian(x, y, 920.0, 545.0, 140.0, 135.0) * (1.0 - w_hc));
            const float w_smile = float(gaussian(x, y, 860.0, 384.0, 10.0, 8.0) * (1.0 - w_hc));
            const float w_lh = float(gaussian(x, y, 735.0, 680.0, 35.0, 18.0));
            if (w_hc + w_head + w_chin + w_chest + w_smile + w_lh > 0.0005f) {
                region.push_back({x, y, w_hc, w_head, w_chin, w_chest, w_smile, w_lh});
            }
        }
    }

    auto base = source;
    auto frame = source;
    for (int i = 0; i < 6 * fps; ++i) {
        const double t = double(i) / fps;

        // 1. Progressive eyelid blink & blissful savoring eye-close during the sip
        double closure = 0.0;
        for (double b_at : {0.42, 4.85}) {
            const double u = t - b_at;
            if (u >= 0.0 && u < 0.22) {
                const double c = u < 0.06 ? ease(u / 0.06) : (u < 0.10 ? 1.0 : 1.0 - ease((u - 0.10) / 0.12));
                closure = std::max(closure, c);
            }
        }
        if (t >= 1.20 && t <= 3.40) {
            const double c_sip = ease((t - 1.20) / 0.35) * (1.0 - ease((t - 2.95) / 0.40));
            closure = std::max(closure, c_sip);
        }

        base = source;
        if (closure > 0.001) {
            for (int y = 280; y < 336; ++y) {
                for (int x = 786; x < 892; ++x) {
                    double y_top, y_bot, cr, cg, cb;
                    const int c_idx = (y * width + x) * 3;
                    if (x >= 822) {
                        const double u = (x - 856.5) / 26.0;
                        y_top = 290.0 + 2.5 * u + 4.5 * u * u;
                        y_bot = 321.5 - 4.5 * u - 4.0 * u * u;
                        const double span = std::max(8.0, y_bot - y_top);
                        const double shift_y = (1.0 - closure) * span * 0.85;
                        sample_rgb(closed_eye, x, y + shift_y, cr, cg, cb);
                        const double above_top = ease((y_top + 1.0 - y) / 3.0);
                        cr = (1.0 - above_top) * cr + above_top * closed_eye[c_idx];
                        cg = (1.0 - above_top) * cg + above_top * closed_eye[c_idx + 1];
                        cb = (1.0 - above_top) * cb + above_top * closed_eye[c_idx + 2];
                    } else {
                        const double u = (x - 804.0) / 13.0;
                        y_top = 299.0 + 9.5 * u;
                        y_bot = 328.5 + 4.0 * u;
                        const double span = std::max(8.0, y_bot - y_top);
                        const double shift = (1.0 - closure) * span * 0.80;
                        sample_rgb(closed_eye, x - 0.25 * shift, y + 0.85 * shift, cr, cg, cb);
                        const double above_top = ease((y_top + 1.0 - y) / 3.0);
                        cr = (1.0 - above_top) * cr + above_top * closed_eye[c_idx];
                        cg = (1.0 - above_top) * cg + above_top * closed_eye[c_idx + 1];
                        cb = (1.0 - above_top) * cb + above_top * closed_eye[c_idx + 2];
                    }
                    const double span = std::max(8.0, y_bot - y_top);
                    const double y_lid = y_top + closure * span;
                    const double lid_cover = 1.0 - ease((y - (y_lid + 1.8)) / 2.8);
                    const double full_close = ease((closure - 0.68) / 0.32);
                    const double rr = (1.0 - full_close) * cr + full_close * closed_eye[c_idx];
                    const double gg = (1.0 - full_close) * cg + full_close * closed_eye[c_idx + 1];
                    const double bb = (1.0 - full_close) * cb + full_close * closed_eye[c_idx + 2];
                    const double eff_a = std::max(lid_cover * ease(closure / 0.12), full_close);
                    if (eff_a > 0.001) {
                        base[c_idx] = std::clamp(int(std::lround((1.0 - eff_a) * base[c_idx] + eff_a * rr)), 0, 255);
                        base[c_idx + 1] = std::clamp(int(std::lround((1.0 - eff_a) * base[c_idx + 1] + eff_a * gg)), 0, 255);
                        base[c_idx + 2] = std::clamp(int(std::lround((1.0 - eff_a) * base[c_idx + 2] + eff_a * bb)), 0, 255);
                    }
                }
            }
        }

        // 2. Cup lift & tilt, head nod, swallow pulse, warm breathing, and post-sip smile
        frame = base;
        const double sip = ease((t - 0.35) / 1.05) * (1.0 - ease((t - 3.10) / 1.50));
        const double swallow = (t >= 1.45 && t <= 2.95) ? std::pow(std::sin(2.0 * pi * (t - 1.45) / 1.50), 2) : 0.0;
        const double tilt_deg = 6.2 * sip + 1.3 * swallow;
        const double angle = tilt_deg * pi / 180.0;
        const double ca = std::cos(angle), sa = std::sin(angle);
        const double lift_y = -3.8 * sip - 1.0 * swallow;
        const double lift_x = 1.5 * sip;
        const double px_piv = 852.0, py_piv = 388.0;

        const double head_nod = 2.4 * sip + 0.6 * swallow;
        const double breath_u = std::clamp((t - 0.5) / 4.0, 0.0, 1.0);
        const double breath = -2.4 * std::pow(std::sin(pi * breath_u), 2);
        const double smile_after = ease((t - 3.1) / 0.7) * (1.0 - ease((t - 5.2) / 0.7));
        const double tap_l = (t >= 3.7 && t <= 4.7) ? std::pow(std::sin(pi * (t - 3.7) / 1.0), 2) : 0.0;

        for (const PixelWeight& pw : region) {
            double dx = 0.0, dy = 0.0;
            if (pw.w_hc > 0.0005f) {
                const double rx_p = pw.x - px_piv;
                const double ry_p = pw.y - py_piv;
                const double rot_dx = rx_p * (ca - 1.0) + ry_p * sa - lift_x;
                const double rot_dy = -rx_p * sa + ry_p * (ca - 1.0) - lift_y;
                dx += pw.w_hc * rot_dx;
                dy += pw.w_hc * rot_dy;
            }
            dy -= pw.w_head * head_nod;
            dx += pw.w_head * (head_nod * 0.35);
            dy -= 1.2 * swallow * pw.w_chin;
            dy -= pw.w_chest * breath;
            dy += 1.8 * smile_after * pw.w_smile;
            dx -= 0.8 * smile_after * pw.w_smile;
            dy -= 2.4 * tap_l * pw.w_lh;

            if (std::abs(dx) + std::abs(dy) > 0.005) {
                double r, g, b;
                sample_rgb(base, pw.x + dx, pw.y + dy, r, g, b);
                const int dest = (pw.y * width + pw.x) * 3;
                frame[dest] = std::clamp(int(std::lround(r)), 0, 255);
                frame[dest + 1] = std::clamp(int(std::lround(g)), 0, 255);
                frame[dest + 2] = std::clamp(int(std::lround(b)), 0, 255);
            }
        }

        // 3. Volumetric rising & curling steam from the moving coffee cup
        const double rim_cx = 792.0 + lift_x;
        const double rim_cy = 366.0 + lift_y - 3.5 * sip;
        const int y_max = std::min(height - 1, int(rim_cy) + 2);
        for (int y = 205; y <= y_max; ++y) {
            const double h = rim_cy - y;
            if (h <= 0.0) continue;
            const double progress = h / 155.0;
            if (progress > 1.0) continue;
            const double phase1 = h * 0.055 - t * 2.8;
            const double phase2 = h * 0.042 - t * 2.1 + 1.7;
            const double cx1 = rim_cx - h * 0.68 + (7.0 + 10.0 * progress) * std::sin(phase1);
            const double cx2 = rim_cx + 12.0 - h * 0.54 + (6.0 + 11.0 * progress) * std::cos(phase2);
            const double w1 = 9.0 + 17.0 * progress;
            const double w2 = 8.0 + 15.0 * progress;
            const double env = ease(progress / 0.14) * (1.0 - ease((progress - 0.35) / 0.65));
            for (int x = 600; x < 835; ++x) {
                if (y > 352 && x > 665) continue;
                const double s1 = std::exp(-std::pow((x - cx1) / w1, 2)) * (0.55 + 0.45 * std::sin(phase1 * 0.7 + x * 0.05));
                const double s2 = std::exp(-std::pow((x - cx2) / w2, 2)) * (0.55 + 0.45 * std::cos(phase2 * 0.8 - x * 0.04));
                const double steam_a = env * (0.15 * s1 + 0.12 * s2);
                if (steam_a > 0.002) {
                    const int dest = (y * width + x) * 3;
                    frame[dest] = std::clamp(int(std::lround(frame[dest] + steam_a * (248.0 - frame[dest]))), 0, 255);
                    frame[dest + 1] = std::clamp(int(std::lround(frame[dest + 1] + steam_a * (232.0 - frame[dest + 1]))), 0, 255);
                    frame[dest + 2] = std::clamp(int(std::lround(frame[dest + 2] + steam_a * (205.0 - frame[dest + 2]))), 0, 255);
                }
            }
        }

        if (std::fwrite(frame.data(), 1, frame.size(), stdout) != frame.size()) return 3;
    }
    return std::fflush(stdout) == 0 ? 0 : 3;
}
