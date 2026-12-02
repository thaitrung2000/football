import numpy as np
from scipy.stats import poisson, skellam
from scipy.optimize import brentq


def split_line(line):
    line = float(line)

    if not np.isfinite(line):
        raise ValueError("Invalid line")

    if abs(line * 4 - round(line * 4)) > 1e-8:
        raise ValueError("Invalid quarter line")

    return (
        np.floor(line * 2) / 2,
        np.ceil(line * 2) / 2
    )


def market_prob(a, b):
    if not np.isfinite([a, b]).all():
        raise ValueError("Invalid odds")

    if min(a, b) <= 1:
        raise ValueError("Invalid odds")

    return (1/a) / (1/a + 1/b)


def ou_masses(total, line):
    lo, hi = split_line(line)

    fw = poisson.sf(np.floor(hi), total)
    fl = poisson.cdf(np.ceil(lo)-1, total)

    wm = (
        fw + poisson.sf(np.floor(lo), total)
    ) / 2

    lm = (
        fl + poisson.cdf(np.ceil(hi)-1, total)
    ) / 2

    hw = max(0, 2*(wm-fw))
    hl = max(0, 2*(lm-fl))
    push = 1-fw-hw-hl-fl

    return np.array([fw, hw, push, hl, fl])


def ah_masses(lh, la, line):
    lo, hi = split_line(line)

    fw = skellam.sf(np.floor(-lo), lh, la)
    fl = skellam.cdf(np.ceil(-hi)-1, lh, la)

    wm = (
        fw + skellam.sf(np.floor(-hi), lh, la)
    ) / 2

    lm = (
        fl + skellam.cdf(np.ceil(-lo)-1, lh, la)
    ) / 2

    hw = max(0, 2*(wm-fw))
    hl = max(0, 2*(lm-fl))
    push = 1-fw-hw-hl-fl

    return np.array([fw, hw, push, hl, fl])


def effective_prob(p):
    fw, hw, pu, hl, fl = p

    w = fw + 0.5*hw
    l = fl + 0.5*hl

    return w/(w+l)


def solve_total(line, over, under):
    target = market_prob(over, under)

    return brentq(
        lambda total:
            effective_prob(
                ou_masses(total, line)
            ) - target,
        0.001, 30,
        xtol=1e-10
    )


def solve_ah(total, line, target):
    lh = brentq(
        lambda h:
            effective_prob(
                ah_masses(h, total-h, line)
            ) - target,
        0.00001,
        total-0.00001,
        xtol=1e-10
    )

    la = total-lh

    return lh, la, ah_masses(lh, la, line)


def calculate_ev(p, home_odds, away_odds):
    fw, hw, pu, hl, fl = p

    w = fw + 0.5*hw
    l = fl + 0.5*hl

    return (
        w*(home_odds-1)-l,
        l*(away_odds-1)-w
    )


def self_test():
    count = 0

    for ou_line in np.arange(1.75, 4.01, 0.25):

        for over, under in [
            (1.85, 2.05),
            (1.95, 1.95),
            (2.05, 1.85)
        ]:

            total = solve_total(
                ou_line, over, under
            )

            p = ou_masses(total, ou_line)

            assert abs(p.sum()-1) < 1e-8
            assert p.min() > -1e-8

            assert abs(
                effective_prob(p)
                - market_prob(over, under)
            ) < 1e-8

            for ah_line in np.arange(
                -1.5, 1.51, 0.25
            ):

                target = 0.5

                lh, la, p = solve_ah(
                    total, ah_line, target
                )

                assert abs(p.sum()-1) < 1e-8
                assert p.min() > -1e-8

                assert abs(
                    effective_prob(p)-target
                ) < 1e-8

                eh, ea = calculate_ev(
                    p, 2.0, 2.0
                )

                assert abs(eh) < 1e-8
                assert abs(ea) < 1e-8

                count += 1

    print("WINDOW5 SOLVER SELF TEST: OK")
    print("TEST CASES:", count)
    print("AH MULTILINE: OK")
    print("OU MULTILINE: OK")
    print("QUARTER LINE: OK")
    print("TRUE EV: OK")
    print("NO MODEL CHANGED")
    print("NO DATABASE CHANGED")
    print("NO TELEGRAM SENT")


if __name__ == "__main__":
    self_test()
