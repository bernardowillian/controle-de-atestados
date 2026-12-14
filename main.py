from app.views.main_window import MainWindow

def main():
    app = MainWindow()
    if app.authenticated:
        app.mainloop()

if __name__ == "__main__":
    main()
