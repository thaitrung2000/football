
import requests

from football_predictor.api_ninjas import APINinjas
from sync_data import init_table, save_match


def sync_results(match_date):
    print("=" * 45)
    print("DONG BO KET QUA TRAN DAU")
    print("Ngay:", match_date)
    print("=" * 45)

    init_table()
    api = APINinjas()

    total_saved = 0
    total_finished = 0

    for league_name, league_code in api.LEAGUES.items():
        print(f"\nDang kiem tra: {league_name}")

        try:
            matches = api.get_matches(
                league_code,
                date=match_date
            )

            finished = 0

            for match in matches:
                status = str(
                    match.get("status", "")
                ).lower()

                home_score = match.get("home_score")
                away_score = match.get("away_score")

                if (
                    status not in ("final", "completed")
                    or type(home_score) is not int
                    or type(away_score) is not int
                    or home_score < 0
                    or away_score < 0
                ):
                    continue

                match["status"] = "final"
                save_match(match, league_name)

                finished += 1
                total_saved += 1

                home = match.get("home_team", {})
                away = match.get("away_team", {})

                print(
                    f"  {home.get('name')} "
                    f"{home_score}-{away_score} "
                    f"{away.get('name')}"
                )

            total_finished += finished

            print(f"So tran da ket thuc: {finished}")

        except requests.RequestException as error:
            print(f"Loi API: {error}")

        except Exception as error:
            print(f"Loi xu ly: {error}")

    print("\n" + "=" * 45)
    print("DONG BO HOAN TAT")
    print("Tong tran da ket thuc:", total_finished)
    print("Tong ban ghi da cap nhat:", total_saved)
    print("=" * 45)

if __name__ == "__main__":
    import argparse
    from datetime import datetime, timedelta
    from zoneinfo import ZoneInfo

    parser = argparse.ArgumentParser()
    parser.add_argument("--days", type=int, default=2)
    parser.add_argument("--date")
    args = parser.parse_args()

    if not 1 <= args.days <= 7:
        raise ValueError("--days phai tu 1 den 7")

    if args.date:
        dates = [args.date]
    else:
        today = datetime.now(
            ZoneInfo("Asia/Ho_Chi_Minh")
        ).date()

        dates = [
            (today - timedelta(days=i)).isoformat()
            for i in reversed(range(args.days))
        ]

    for match_date in dates:
        sync_results(match_date)
