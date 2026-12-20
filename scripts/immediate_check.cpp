// Directly retain two literal 10-bit windows. Integers are in units of 2^-50.
// Usage: compile with C++17 or newer, run with no arguments to print checks.
#include <algorithm>
#include <array>
#include <cstdint>
#include <iostream>
#include <stdexcept>
#include <string>
#include <vector>

using Cash = std::int64_t;
using Band = std::array<Cash,4>;
using Choices = std::array<int,4>;
using Moves = std::array<int,3>;

bool crosses(unsigned digits) {
  return (digits & 255u) == 255u || __builtin_popcount(digits) >= 10;
}

std::vector<Moves> graph() {
  std::vector<unsigned> queue{0};
  std::vector<int> ids(1u << 20, -1);
  ids[0] = 0;
  std::vector<Moves> moves;
  for (size_t i = 0; i < queue.size(); ++i) {
    Moves e{};
    for (int x = -1; x <= 1; ++x) {
      unsigned raw = 2 * (queue[i] & 1023u) + (x == 1);
      unsigned sub = queue[i] >> 10;
      if (x) sub = 2 * sub + (x == 1);
      if (crosses(sub)) {
        for (int distance = 0; ; ++distance, raw = 2 * (raw & 1023u) + 1) {
          if (distance > 7) throw std::runtime_error("Incorrect terminal window");
          if (crosses(raw)) {
            e[x+1] = -1 - distance;
            break;
          }
        }
      } else {
        if (crosses(raw)) throw std::runtime_error("Binary alarm without informative crossing");
        unsigned index = ((sub & 1023u) << 10) + (raw & 1023u);
        if (ids[index] < 0) {
          ids[index] = static_cast<int>(queue.size());
          queue.push_back(index);
        }
        e[x+1] = ids[index];
      }
    }
    moves.push_back(e);
  }
  return moves;
}

void test(const std::string &name, const std::vector<Moves> &moves, Band price, Choices maxgap) {
  std::cout << name;
  for (int m = 0; m <= 24; ++m) {
    std::vector<Cash> current(moves.size()), prev(moves.size());
    for (int t = 24; t >= 1; --t) {
      const int k = t==14 ? 0 : t==15 ? 1 : t==22 ? 2 : t==23 ? 3 : -1;
      Cash regular = price[(t>15)+(t>18)+(t>23)];
      Cash strict = k < 2 ? price[1] : price[3];
      auto get = [&](int code) -> Cash {
        if (code >= 0) return current[code];
        if (t <= m) return Cash(1) << (50-t);
        return ((k < 0 || -1-code <= maxgap[k]) ? regular : strict) << (24-t);
      };
      for (size_t j = 0; j < moves.size(); ++j) {
        auto e = moves[j];
        Cash minus = get(e[0]), idle = get(e[1]), plus = get(e[2]);
        Cash change = t <= m ? minus + plus : 2*plus;
        prev[j] = std::max(change,2*std::max(minus,idle));
      }
      current.swap(prev);
    }
    std::cout << ' ' << current.front();
  }
  std::cout << '\n';
}

int main() {
  auto moves = graph();
  std::cerr << moves.size() << " window pairs\n";
  const Band preferred{3326845,2544115,1656544,1355529};
  const Choices target{1,0,1,0};
  test("nominal",moves,{3211264,2535095,1647524,1346509},target);
  test("range",moves,{3309295,2544115,1656544,1355529},target);
  test("priority",moves,preferred,target);
  for (int i=0; i<4; ++i) {
    Choices trial{};
    trial[i] = target[i]+1;
    int time = i<2 ? i+14 : i+20;
    test("raise-"+std::to_string(time),moves,preferred,trial);
  }
}
