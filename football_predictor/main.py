from football_predictor.predict import predict_match


def main():
    print("=" * 45)
    print("       FOOTBALL PREDICTION BOT")
    print("=" * 45)

    home_team = input("Nhap ten doi chu nha: ")
    away_team = input("Nhap ten doi khach: ")

    print("\nDang tinh toan du doan...")

    # Muc ban ky vong tam thoi de kiem tra mo hinh
    home_xg = 1.6
    away_xg = 1.1

    result = predict_match(home_xg, away_xg)

    print("\n========== KET QUA DU DOAN ==========")
    print(f"{home_team}: {result['home_win']}%")
    print(f"Hoa: {result['draw']}%")
    print(f"{away_team}: {result['away_win']}%")

    print("\n5 ty so co kha nang cao:")

    for home, away, probability in result["top_scores"]:
        print(f"{home}-{away}: {probability * 100:.2f}%")

    print("\nLuu y: Day la mo hinh thu nghiem,")
    print("chua su dung du lieu thuc te cua hai doi.")


if __name__ == "__main__":
    main()