"""Frozen executable entry point: dispatch spawn workers before importing Qt."""
import multiprocessing
import sys

if __name__ == '__main__':
    multiprocessing.freeze_support()
    if len(sys.argv) == 3 and sys.argv[1] == '--self-test':
        from voxel_mapper.studio.frozen_check import main
        raise SystemExit(main(sys.argv[2]))
    from voxel_mapper.studio.desktop import main
    main()
