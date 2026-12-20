// Independent exhaustive check of the largest deployed joint order games.
// C++17. Each trial has 13 fair bits, and all tests share the bit of a row.
// Compile and run with scripts/order_tree_check.py; no input files required.
#include <algorithm>
#include <array>
#include <cstdint>
#include <iostream>
#include <stdexcept>
#include <vector>

namespace {
constexpr int n = 13;
constexpr int base = n + 1;

struct Counts {
    int16_t nominal = -1;
    int16_t extended = -1;
};

template <int K, int B>
class Enumerate {
    // For each condition retain both actual counts of failures. We never
    // remove a column or infer intermediate upper or lower bounds on risk.
    static constexpr int limit = n - K;
    static constexpr int codes = base * (limit + 1);
    static constexpr int masks = 1 << B;
    using State = std::array<int, B>;
    int choose[codes + B + 1][B + 1]{};
    std::vector<Counts> memo;
    unsigned long long nodes = 0;
    unsigned long long moves = 0;

    int index(const State& state) const {
        // Permuting the named conditions permutes the available bit masks.
        // The sorted codes plus their indices form a strict B-combination.
        int rank = 0;
        for (int i = 0; i < B; ++i)
            rank += choose[state[i] + i][i + 1];
        return rank;
    }

    Counts evaluate(int t, State state, int lost, int unfavorable) {
        // A whole-row failure increments lost. A row not both favorable
        // and passing every nominal test increments unfavorable.
        for (int x : state)
            if (x / base > limit) return {0, 0}; // irrevocable failure of every test
        std::sort(state.begin(), state.end());
        if (lost > 1 || unfavorable > 2) {
            // Neither counter can ever decrease.
            lost = 2;
            unfavorable = 3;
        }
        int id = ((t * choose[codes + B - 1][B] + index(state)) * 3 + lost) * 4 + unfavorable;
        Counts& answer = memo.at(id);
        if (answer.nominal >= 0) return answer;
        ++nodes;
        if (t == n) {
            bool average_error = false, opposite_error = false, unanimous = true;
            for (int x : state) {
                int visible = x / base, other = x % base;
                average_error |= visible + other >= n;
                opposite_error |= other > n / 2;
                unanimous &= visible == 0;
            }
            answer.nominal = average_error || (unanimous && opposite_error);
            answer.extended = answer.nominal || (lost <= 1 && unfavorable <= 2);
            return answer;
        }
        answer = {0, 0};
        // Enumerate each pair of labeled failure vectors, including
        // interchanges of heads and tails. Choose the vectors *before*
        // the bit. Optimize the two procedures independently.
        for (int left = 0; left < masks; ++left) {
            for (int right = 0; right < masks; ++right) {
                ++moves;
                State next_left{}, next_right{};
                for (int i = 0; i < B; ++i) {
                    int x = (left >> i) & 1, y = (right >> i) & 1;
                    next_left[i] = state[i] + base * x + y;
                    next_right[i] = state[i] + base * y + x;
                }
                // If both masks are zero the column states agree, so an
                // arbitrary tie break (left) has the same total. If neither
                // is zero neither face earns a favorable nominal success.
                Counts a = evaluate(t + 1, next_left, lost + (left != 0),
                                    unfavorable + (left != 0));
                Counts b = evaluate(t + 1, next_right, lost + (right != 0),
                                    unfavorable + (right != 0 || left == 0));
                answer.nominal = std::max<int>(answer.nominal, a.nominal + b.nominal);
                answer.extended = std::max<int>(answer.extended, a.extended + b.extended);
            }
        }
        return answer;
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
        memo.resize((n + 1) * count * 3 * 4);
        Counts answer = evaluate(0, {}, 0, 0);
        if (answer.nominal <= 0 || answer.extended < answer.nominal)
            throw std::logic_error("inconsistent terminal events");
        std::cout << K << ' ' << B << ' ' << answer.nominal << ' '
                  << answer.extended << ' ' << nodes << ' ' << moves << std::endl;
    }
};
}

int main() {
    Enumerate<11, 3>().check();
    Enumerate<12, 4>().check();
    Enumerate<11, 4>().check();
}
