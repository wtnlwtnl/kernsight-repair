// Regression check on valid, disjoint buffers. Compile within a pinned
// snmalloc snapshot, using the same entry points as its performance target.
#include <test/measuretime.h>
#include <test/opt.h>
#define SNMALLOC_NAME_MANGLE(a) our_##a
#include "override/memcpy.cc"

#include <cstdio>
#include <set>

template<bool Checked>
bool verify(size_t n)
{
  constexpr size_t pad = 32;
  size_t length = n + 2 * pad;
  auto* a = static_cast<unsigned char*>(ThreadAlloc::get().alloc(length));
  auto* b = static_cast<unsigned char*>(ThreadAlloc::get().alloc(length));
  if (!a || !b || a == b)
    return false;
  for (size_t i = 0; i < length; ++i)
  {
    a[i] = static_cast<unsigned char>((i * 37 + n) % 251);
    b[i] = 255;
  }
  const bool returned = memcpy<Checked>(b + pad, a + pad, n) == b + pad;
  bool ok = returned;
  for (size_t i = 0; i < length; ++i)
  {
    const auto expected = static_cast<unsigned char>((i * 37 + n) % 251);
    if (a[i] != expected || b[i] != (pad <= i && i < pad + n ? expected : 255))
      ok = false;
  }
  ThreadAlloc::get().dealloc(b);
  ThreadAlloc::get().dealloc(a);
  return ok;
}

int main()
{
  std::set<size_t> sizes;
  for (size_t i = 0; i <= 1024; ++i)
    sizes.insert(i);
  for (size_t i = 1024; i < 8192; i += 256)
    for (size_t j : {0, 5})
      sizes.insert(i + j);
  for (size_t i = 1024; i <= 131072; i *= 2)
  {
    sizes.insert(i - 1);
    sizes.insert(i);
    sizes.insert(i + 1);
    sizes.insert(i + 5);
  }
  for (auto size : sizes)
    if (!verify<true>(size) || !verify<false>(size))
      return 1;
  std::printf("bytes and returns OK %zu x 2\n", sizes.size());
  return 0;
}
