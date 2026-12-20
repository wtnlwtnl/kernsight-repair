// Independent literal-window proof. No Python source or memo tables are read.
// Print risk numerators with denominator 2^50 for m=0,...,24.
#include <algorithm>
#include <array>
#include <cassert>
#include <cstdint>
#include <fstream>
#include <iostream>
#include <map>
#include <stdexcept>
#include <utility>
#include <vector>

using namespace std;
using Money = int64_t;
using Memory = pair<int, int>;  // last ten raw, last ten informative (1024 = pending)
const int alarm = -1, pending = 1024;
const Money one = Money(1) << 26;
const int horizon = 24;

int push_bit(int window, bool positive) {
  if (window == pending)
    return pending;
  unsigned x = (window << 1) | unsigned(positive);
  if ((x & 255) == 255 || __builtin_popcount(x) >= 10)
    return pending;
  return x & 1023;
}

class Audit {
  vector<Memory> states;
  map<Memory, int> ids;
  vector<array<int, 3>> next;
  vector<array<int, 3>> free;
  int add(Memory m) {
    auto [where, created] = ids.emplace(m, int(states.size()));
    if (created)
      states.push_back(m);
    return where->second;
  }
public:
  Audit() {
    add({0,0});
    for (size_t i = 0; i < states.size(); i++) {
      auto [raw, info] = states[i];
      array<int,3> edge{}, no_wait{};
      for (int sign = -1; sign <= 1; sign++) {
        int x = push_bit(raw, sign > 0);
        int y = sign == 0 ? info : push_bit(info, sign > 0);
        edge[sign+1] = x == pending ? alarm : add({x,y});
        no_wait[sign+1] = y == pending ? alarm : edge[sign+1];
      }
      next.push_back(edge);
      free.push_back(no_wait);
    }
    cout << "states " << states.size() << '\n';
  }

  void calculate(const string &key, int deferred, array<Money,4> prices) const {
    cout << key;
    for (int m=0; m<=horizon; ++m) {
      vector<Money> value(states.size()), tmp(states.size());
      for (int t=horizon; t>=1; t--) {
        const auto &moves = (deferred & (1 << t)) ? next : free;
        Money cost = (t <= m ? one : prices[(t>15)+(t>18)+(t>23)]) << (horizon-t);
        auto payoff = [&](int to){return to==alarm ? cost : value[to];};
        for (size_t k=0; k<value.size(); k++) {
          const auto &edge = moves[k];
          Money minus=payoff(edge[0]), idle=payoff(edge[1]), plus=payoff(edge[2]);
          tmp[k]=max(2*max(minus,idle), t<=m ? minus+plus : 2*plus);
        }
        tmp.swap(value);
      }
      cout << " " << value[0];
    }
    cout << '\n';
  }
};

void replay(const char *file) {
  ifstream input(file);
  vector<int> tree{0};
  string letters;
  if (!(input >> letters) || letters.size()!=8191*2)
    throw runtime_error("Expected 8191 choices for two faces");
  for (size_t k=0; k<letters.size(); k+=2)
    tree.push_back(stoi(letters.substr(k,2),nullptr,16));
  int errors=0,reports=0;
  for (unsigned schedule=0; schedule<8192; ++schedule) {
    int current=1;
    int observations[4]={}, counterfactual[4]={};
    for (int i=0; i<13; i++) {
      int bit=(schedule>>i)&1;
      for (int j=0; j<4; j++) {
        observations[j]+=(tree.at(current)>>(4*bit+j))&1;
        counterfactual[j]+=(tree.at(current)>>(4*(1-bit)+j))&1;
      }
      current=2*current+bit;
    }
    int votes=*min_element(observations,observations+4);
    bool bad=false;
    if (votes>=11) {
      reports++;
      for(int j=0; j<4; j++)
        if (observations[j]+counterfactual[j]<=13 || (votes==13 && counterfactual[j]<=6))
          bad=true;
    }
    errors+=int(bad);
  }
  cout << "witness " << reports << " " << errors << '\n';
}

int main(int argc, char **argv) {
  if (argc!=2) return 1;
  replay(argv[1]);
  Audit a;
  const int wait=(1<<14)|(1<<15)|(1<<22)|(1<<23);
  map<string,array<Money,4>> charges = {
      {"nominal", {3211264,2535095,1647524,1346509}},
      {"range", {3309295,2544115,1656544,1355529}},
      {"priority",{3326845,2544115,1656544,1355529}}};
  for (const auto &[name,r] : charges) {
    a.calculate(name+"-revised",wait,r);
    a.calculate(name+"-binary",(1<<25)-1,r);
    a.calculate(name+"-immediate",0,r);
  }
  for (int j: {14,15,22,23})
    a.calculate("without-"+to_string(j),wait^(1<<j),charges["priority"]);
}
