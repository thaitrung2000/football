
from datetime import datetime, timedelta
import requests

from football_predictor.api_ninjas import APINinjas
from sync_data import init_table, save_match


def collect_date(api, match_date):
    total_saved = 0

    for league_name, league_code in api.LEAGUES.items():
        print(f"\nDang lay: {league_name}")

        try:
            matches = api.get_matches(
                league_code,
                date=match_date
            )

            saved = 0

            for match in matches:
                if not match.get("game_id"):
                    continue

                save_match(match, league_name)
                saved += 1

            total_saved += saved
            print(f"So tran da luu: {saved}")

        except requests.RequestException as error:
            print(f"Loi API: {error}")

    return total_saved


def main():
    print("=" * 45)
    print("THU THAP DU LIEU MUA GIAI 2026-2027")
    print("=" * 45)

    start_text = input("Nhap ngay bat dau (YYYY-MM-DD): ")
    end_text = input("Nhap ngay ket thuc (YYYY-MM-DD): ")

    try:
        start_date = datetime.strptime(
            start_text, "%Y-%m-%d"
        ).date()

        end_date = datetime.strptime(
            end_text, "%Y-%m-%d"
        ).date()

    except ValueError:
        print("Ngay khong hop le!")
        return

    if start_date > end_date:
        print("Ngay bat dau phai truoc ngay ket thuc!")
        return

    if (end_date - start_date).days > 30:
        print("Moi lan chi nen thu thap toi da 31 ngay.")
        return

    init_table()
    api = APINinjas()

    current_date = start_date
    total = 0

    while current_date <= end_date:
        date_text = current_date.isoformat()

        print(f"\n========== {date_text} ==========")

        total += collect_date(api, date_text)

        current_date += timedelta(days=1)

    print("\n================================")
    print("HOAN TAT THU THAP")
    print("Tong luot ban ghi da cap nhat:", total)
    print("================================")


if __name__ == "__main__":
    main()
