# Maximum subarray sum (Kadane's algorithm): the best sum ending here is either this value alone
# or this value added to the best sum ending at the previous position.
import sys


def main() -> None:
    data = sys.stdin.buffer.read().split()
    n = int(data[0])
    best = cur = int(data[1])
    for i in range(2, n + 1):
        x = int(data[i])
        cur = x if cur < 0 else cur + x
        if cur > best:
            best = cur
    print(best)


main()
