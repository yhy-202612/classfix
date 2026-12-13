import sys

PLAYER_ARG = "--play-video"

if __name__ == "__main__":
    if sys.argv[1:] == ["--fetch-desktop-goose"]:
        from evetech.goose_install import GooseInstallError, install_goose

        try:
            install_goose(portable=True)
        except GooseInstallError:
            raise SystemExit(2)
        raise SystemExit(0)

    if sys.argv[1:2] == [PLAYER_ARG]:
        from evetech.ui.player import player_main

        raise SystemExit(player_main(sys.argv[2:]))

    from evetech.memory_cleanup import ELEVATED_CLEANUP_ARG, run_elevated_cleanup

    if sys.argv[1:] == [ELEVATED_CLEANUP_ARG]:
        raise SystemExit(run_elevated_cleanup())

    from evetech.app import main

    raise SystemExit(main())
