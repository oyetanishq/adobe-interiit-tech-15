// Build-time smoke test for the C++ executor: read two numbers, print their sum.
#include <iostream>
int main() {
    long long a, b;
    std::cin >> a >> b;
    std::cout << a + b << "\n";
}
