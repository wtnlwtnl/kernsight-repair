// Direct C++17 enumeration of histories with one protected positive limit.
// Unlike the reduced Python recursion, this retains all named columns,
// tabulates failures on the visible and hidden faces separately, and
// takes no shortcuts for games whose error is already attainable.
#include <algorithm>
#include <array>
#include <cstdint>
#include <iostream>
#include <vector>

namespace {
constexpr int n = 13;
constexpr int base = n + 1;

template <int K, int B>
class Enumerate {
    static constexpr int limit = n - K;
    static constexpr int codes = base * (limit + 1);
    static constexpr int masks = 1 << B;
    static constexpr int joints = 3 * base + 1;
    using State = std::array<int, B>;
    int choose[codes + B + 1][B + 1]{};
    std::vector<int16_t> memo;
    uint64_t nodes = 0;
    uint64_t moves = 0;

    int index(const State& state) const {
        // Only rename columns. Rank the multiset by the corresponding
        // strict combination after adding the position within the array.
        int rank = 0;
        for (int i = 0; i < B; ++i)
            rank += choose[state[i] + i][i + 1];
        return rank;
    }

    int evaluate(int t, State state, int g, int e, int p, int q) {
        for (int x : state)
            if (x / base > limit) return 0; // every positive test requires nominal
        std::sort(state.begin(), state.end());
        // g counts rows with a nominal miss, e those without a favorable
        // nominal pass. p and q count joint failures at the chosen limit.
        // Each pair can be coalesced once its event is impossible.
        const int finer = (g > 1 || e > 2) ? 5 : 2 * g + e;
        const int pref = p > 2 ? joints - 1 : p * base + q;
        size_t row = t * choose[codes + B - 1][B] + index(state);
        int16_t& answer = memo.at((row * 6 + finer) * joints + pref);
        if (answer >= 0) return answer;
        ++nodes;
        if (t == n) {
            bool ordinary = false, opposite = false, unanimous = true;
            for (int x : state) {
                const int v = x / base, o = x % base;
                ordinary |= v + o >= n;
                opposite |= o > n / 2;
                unanimous &= v == 0;
            }
            answer = ordinary || (unanimous && opposite) ||
                     (p <= 2 && p + q >= n) || (g <= 1 && e <= 2);
            return answer;
        }
        int best = 0;
        for (int l = 0; l < masks; ++l) {
            for (int r = 0; r < masks; ++r) {
                State left{}, right{};
                for (int i = 0; i < B; ++i) {
                    const int x = (l >> i) & 1, y = (r >> i) & 1;
                    left[i] = state[i] + base * x + y;
                    right[i] = state[i] + base * y + x;
                }
                // A failure at zero forces a failure at the preferred
                // positive point. A tie in both masks and both joint
                // votes at a passing row admits either orientation.
                for (int a = l != 0; a <= 1; ++a) {
                    for (int b = r != 0; b <= 1; ++b) {
                        ++moves;
                        const bool good_l = !l && (r || a <= b);
                        const bool good_r = !r && !good_l;
                        int heads = evaluate(t+1, left, g+!!l, e+!good_l, p+a, q+b);
                        int tails = evaluate(t+1, right, g+!!r, e+!good_r, p+b, q+a);
                        best = std::max(best, heads + tails);
                    }
                }
            }
        }
        answer = static_cast<int16_t>(best);
        return best;
    }

public:
    void check() {
        static_assert(K == 11 || K == 12);
        static_assert(B == 3 || B == 4);
        for (int m = 0; m <= codes + B; ++m) {
            choose[m][0] = 1;
            for (int i = 1; i <= std::min(m, B); ++i)
                choose[m][i] = choose[m-1][i] + choose[m-1][i-1];
        }
        const size_t count = choose[codes + B - 1][B];
        memo.assign((n + 1) * count * 6 * joints, -1);
        int answer = evaluate(0, {}, 0, 0, 0, 0);
        std::cout << K << ' ' << B << ' ' << answer << ' '
                  << nodes << ' ' << moves << std::endl;
    }
};
}

int main() {
    Enumerate<11, 3>().check();
    Enumerate<12, 4>().check();
    Enumerate<11, 4>().check();
}
