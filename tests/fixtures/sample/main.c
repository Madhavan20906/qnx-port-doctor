#define _GNU_SOURCE
#include <sys/epoll.h>
#include <sys/socket.h>
#include <sys/prctl.h>
#include <linux/can.h>
#include <sched.h>
#include <time.h>
/* epoll_create1 in a comment must not count */
static const char *s = "epoll_wait( in a string must not count";

#if defined(__linux__)
#include <sys/eventfd.h>
static int efd(void) { return eventfd(0, 0); }
#elif defined(__APPLE__)
static int efd(void) { return -1; }
#endif

int main(void) {
    int ep = epoll_create1(0);
    struct timespec ts; clock_gettime(CLOCK_MONOTONIC_RAW, &ts);
    cpu_set_t set; CPU_ZERO(&set); CPU_SET(0, &set);
    sched_setaffinity(0, sizeof set, &set);
    prctl(PR_SET_NAME, "worker");
    int fd = memfd_create("buf", 0);
    FILE *f = fopen("/proc/cpuinfo", "r");
    int sock = socket(AF_INET, SOCK_DGRAM, 0);
    return ep + fd + sock + (f != 0) + efd();
}
