// Link the actual patched Log.cpp. Only thread naming needs the rest of i2pd.
#include "Log.h"
#include <algorithm>
#include <filesystem>
#include <iterator>
#include <stdexcept>

namespace i2p::util { void SetThreadName(const char*) {} }

namespace {
constexpr std::size_t limit = 4096;

std::string read(const std::string& path) {
    std::ifstream file(path, std::ios::binary);
    if (!file) throw std::runtime_error("missing " + path);
    return {std::istreambuf_iterator<char>(file), std::istreambuf_iterator<char>()};
}

bool check(const std::string& path, const std::string& message, std::size_t extra) {
    using namespace i2p::log;
    auto& log = Logger();
    log.SetTimeFormat("T");
    log.SetFileRotation(limit, 3);

    // Use one fixed timestamp and the real thread ID formatter, independent of locale.
    auto first = std::make_shared<LogMsg>(eLogInfo, 1700000000, std::string(message));
    auto last = std::make_shared<LogMsg>(eLogInfo, 1700000000, "next");
    const auto id = std::hash<std::thread::id>{}(first->tid) % 1000;
    const auto prefix = "T@" + std::to_string(id) + "/info - ";
    const auto line = prefix + message + "\n";
    const auto next = prefix + "next\n";
    // Leave room for precisely the encoded line, or one byte less. Preserve
    // existing CRLF bytes verbatim when appending to a pre-upgrade log.
    const std::string seed = std::string(limit - line.size() - 2 + extra, 'a') + "\r\n";
    if (std::filesystem::exists(path) || std::filesystem::exists(path + ".1"))
        throw std::runtime_error("use an empty test directory");
    std::ofstream(path, std::ios::binary) << seed;
    log.SendTo(path);
    log.Append(first);
    log.Append(last);
    std::weak_ptr<LogMsg> pending = last;
    last.reset();
    log.Start();
    const auto deadline = std::chrono::steady_clock::now() + std::chrono::seconds(10);
    while (!pending.expired() && std::chrono::steady_clock::now() < deadline)
        std::this_thread::sleep_for(std::chrono::milliseconds(5));
    log.Stop();
    if (!pending.expired()) throw std::runtime_error("log did not drain");

    const auto archive = read(path + ".1");
    const auto active = read(path);
    const auto expected = extra ? seed : seed + line;
    const auto current = extra ? line + next : next;
    std::cout << path << " seed=" << seed.size() << " line=" << line.size()
              << " archive=" << archive.size() << " active=" << active.size()
              << " archive-CR=" << std::count(archive.begin(), archive.end(), '\r')
              << " archive-LF=" << std::count(archive.begin(), archive.end(), '\n') << std::endl;
    return archive == expected && active == current &&
           archive.size() <= limit && active.size() <= limit && !std::filesystem::exists(path + ".2");
}
}

int main() {
    bool ok = check("exact.log", "edge", 0);
    ok &= check("over.log", "edge", 1);
    ok &= check("embedded.log", "one\ntwo", 0);
    if (!ok) std::cerr << "Rotation changed the bytes or crossed the 4096-byte limit\n";
    return ok ? 0 : 1;
}
