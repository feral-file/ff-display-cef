// Compare compositor captures when the page and a video have independent clocks.
// The decoded clip identifies frames only. No pixel is masked or resampled in
// the final comparison. Manifest rows are: animation_step A|B capture.ppm
#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <fstream>
#include <iostream>
#include <limits>
#include <map>
#include <sstream>
#include <stdexcept>
#include <string>
#include <vector>

namespace {
using Bytes = std::vector<unsigned char>;
constexpr int kSide = 108;
constexpr int kSamples = kSide * kSide * 3;
struct Region { int x, y, side; };
struct Picture { int width, height; Bytes rgb; };

Picture Load(const std::string& path) {
  std::ifstream in(path, std::ios::binary);
  std::string magic;
  int w, h, maxval;
  if (!(in >> magic >> w >> h >> maxval) || magic != "P6" || maxval != 255 ||
      w <= 0 || h <= 0 || w > 8192 || h > 8192 || in.get() != '\n')
    throw std::runtime_error("Expected 8-bit P6 image: " + path);
  Bytes data(static_cast<size_t>(w) * h * 3);
  if (!in.read(reinterpret_cast<char*>(data.data()), data.size()) || in.peek() != EOF)
    throw std::runtime_error("Unexpected RGB length: " + path);
  return {w, h, std::move(data)};
}

int Identify(const Picture& image, Region roi, const Bytes& clip) {
  if (roi.side <= 0 || roi.side % kSide || roi.x < 0 || roi.y < 0 ||
      roi.x > image.width - roi.side || roi.y > image.height - roi.side)
    throw std::runtime_error("Invalid video region or non-integral downsampling");
  const int scale = roi.side / kSide;
  std::vector<double> sample(kSamples);
  for (int y = 0; y < roi.side; ++y) {
    for (int x = 0; x < roi.side; ++x) {
      int pixel = (roi.y + y) * image.width + roi.x + x;
      int bin = (y / scale) * kSide + x / scale;
      for (int c = 0; c < 3; ++c)
        sample[bin * 3 + c] += image.rgb[pixel * 3 + c];
    }
  }
  for (double& v : sample) v /= scale * scale;
  int index = -1;
  double first = std::numeric_limits<double>::infinity(), second = first;
  for (size_t offset = 0; offset < clip.size(); offset += kSamples) {
    double sum = 0;
    for (int i = 0; i < kSamples; ++i) {
      double d = sample[i] - clip[offset + i];
      sum += d * d;
    }
    double rms = std::sqrt(sum / kSamples);
    if (rms < first) {
      second = first;
      first = rms;
      index = static_cast<int>(offset / kSamples);
    } else {
      second = std::min(second, rms);
    }
  }
  std::cout << " frame=" << index << " rms=" << first << " runner_up=" << second;
  // Reject ambiguous frames instead of pairing by visual similarity across arms.
  if (first > 6 || second < first * 1.5 + 1) return -1;
  return index;
}

int Compare(const char* path, Region roi, std::istream& manifest) {
  std::ifstream input(path, std::ios::binary | std::ios::ate);
  auto size = input.tellg();
  if (size < 2 * kSamples || size > 512 * 1024 * 1024 || size % kSamples)
    throw std::runtime_error("Expected at least two complete 108x108 RGB24 frames");
  Bytes clip(static_cast<size_t>(size));
  input.seekg(0);
  if (!input.read(reinterpret_cast<char*>(clip.data()), size))
    throw std::runtime_error("Failed to read clip");

  using Arms = std::array<std::vector<std::string>, 2>;
  std::map<std::pair<int,int>, Arms> groups;
  std::map<int,int> coverage;
  int ambiguous = 0, unpaired = 0, compared = 0, failed = 0;
  std::string row;
  while (std::getline(manifest, row)) {
    std::istringstream line(row);
    int step;
    std::string arm, name, extra;
    if (!(line >> step >> arm >> name) || line >> extra || step < 0 ||
        (arm != "A" && arm != "B"))
      throw std::runtime_error("Invalid manifest row: " + row);
    coverage.try_emplace(step, 0);
    std::cout << row;
    int frame = Identify(Load(name), roi, clip);
    std::cout << (frame < 0 ? " ambiguous" : "") << '\n';
    if (frame < 0) { ++ambiguous; continue; }
    groups[{step, frame}][arm == "B"].push_back(name);
  }
  for (const auto& [key, arms] : groups) {
    if (arms[0].empty() || arms[1].empty()) {
      unpaired += arms[0].size() + arms[1].size();
      continue;
    }
    auto ref = Load(arms[0].front());
    // Compare all duplicates against one fixed reference. Never choose the
    // best-looking A/B pair or count duplicates as independent matches.
    size_t worst = 0;
    for (const auto& arm : arms) {
      for (const auto& file : arm) {
        auto other = Load(file);
        if (other.width != ref.width || other.height != ref.height)
          throw std::runtime_error("Display dimensions changed");
        size_t delta = 0;
        for (size_t i = 0; i < ref.rgb.size(); i += 3)
          delta += ref.rgb[i] != other.rgb[i] || ref.rgb[i+1] != other.rgb[i+1] ||
                   ref.rgb[i+2] != other.rgb[i+2];
        worst = std::max(worst, delta);
      }
    }
    ++compared;
    ++coverage[key.first];
    failed += worst != 0;
    std::cout << "step=" << key.first << " frame=" << key.second
              << " changed_pixels=" << worst << "/" << ref.rgb.size()/3 << '\n';
  }
  std::cout << "compared=" << compared << " failed=" << failed
            << " unpaired=" << unpaired << " ambiguous=" << ambiguous << '\n';
  if (failed) return 1;
  for (const auto& [step, count] : coverage)
    if (!count) return 2;
  return compared ? 0 : 2;
}
}  // namespace

int main(int argc, char** argv) try {
  if (argc != 5)
    throw std::runtime_error("compare-video clip.rgb x y side < manifest");
  return Compare(argv[1], {std::stoi(argv[2]), std::stoi(argv[3]), std::stoi(argv[4])}, std::cin);
} catch (const std::exception& error) {
  std::cerr << error.what() << '\n';
  return 2;
}
