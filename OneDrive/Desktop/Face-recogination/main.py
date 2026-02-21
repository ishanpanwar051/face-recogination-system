import warnings

# Ignore pkg_resources deprecation warning (face_recognition dependency)
warnings.filterwarnings(
    "ignore",
    message=".*pkg_resources is deprecated.*",
    category=UserWarning,
)

import gui


def main():
    gui.start_gui()


if __name__ == "__main__":
    main()
