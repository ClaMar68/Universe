from importlib.metadata import version

def main():
    print("=" * 60)
    print("Universe Simulator")
    print(f"Version: {version('universe-simulator')}")
    print("Project initialized")
    print("=" * 60)

if __name__ == "__main__":
    main()