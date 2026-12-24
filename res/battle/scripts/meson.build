subdir('common_anims')
subdir('effects')
subdir('subscripts')

relative_build_dir = fs.relative_to(meson.current_build_dir(), meson.project_build_root())

be_seq_target_name = 'be_seq.narc'
waza_seq_target_name = 'waza_seq.narc'

sub_seq_basename = 'sub_seq'
sub_seq_narc_name = sub_seq_basename + '.narc'
sub_seq_naix_name = sub_seq_basename + '.naix'

be_seq_private_dir = relative_build_dir / be_seq_target_name + '.p'
sub_seq_private_dir = relative_build_dir / sub_seq_narc_name + '.p'
waza_seq_private_dir = relative_build_dir / waza_seq_target_name + '.p'

be_seq_narc = custom_target(be_seq_target_name,
    output: be_seq_target_name,
    input: script_bin_gen.process(
        effect_script_files,
        extra_args: ['--out-dir', be_seq_private_dir],
        depends: [text_banks],
    ),
    command: [
        nitroarc_exe,
        '--create',
        '--file', '@OUTPUT0@',
        '@PRIVATE_DIR@',
    ],
)

sub_seq_narc = custom_target(sub_seq_narc_name,
    output: [
        sub_seq_narc_name,
        sub_seq_naix_name,
    ],
    input: script_bin_gen.process(
        subscript_files,
        extra_args: ['--out-dir', sub_seq_private_dir],
        depends: [
            text_banks,
            pl_sound_data_sdat,
        ],
    ),
    command: [
        nitroarc_exe,
        '--create',
        '--index',
        '--files-from', sub_seq_narc_order,
        '--file', '@OUTPUT0@',
        '@PRIVATE_DIR@',
    ],
)

if(get_option('skip_anim_scripts') == false)
waza_seq_narc = custom_target(waza_seq_target_name,
    output: waza_seq_target_name,
    input: script_bin_gen.process(
        move_script_srcs, # comes from `res/moves`
        extra_args: [
            '--out-dir', waza_seq_private_dir,
            '--parent-dir',
        ],
        depends: [text_banks],
        preserve_path_from: move_script_srcdir,
    ),
    command: [
        nitroarc_exe,
        '--create',
        '--files-from', move_scripts_order,
        '--file', '@OUTPUT0@',
        '@PRIVATE_DIR@',
    ],
)
endif

nitrofs_files += be_seq_narc
nitrofs_files += sub_seq_narc
if(get_option('skip_anim_scripts') == false)
nitrofs_files += waza_seq_narc
endif

naix_headers += sub_seq_narc[1]

# The runtime refuses a script that doesn't fit its buffer or its return
# stack, which is a poor way to learn about it. Check the compiled members
# and the call graph here instead, so oversized or over-nested content fails
# the build that produced it.
battle_script_narcs = [
    '--narc', 'be_seq=' + be_seq_narc.full_path(),
    '--narc', 'sub_seq=' + sub_seq_narc[0].full_path(),
]
battle_script_archives = [be_seq_narc, sub_seq_narc[0]]
if(get_option('skip_anim_scripts') == false)
battle_script_narcs += ['--narc', 'waza_seq=' + waza_seq_narc.full_path()]
battle_script_archives += waza_seq_narc
endif

custom_target('battle_script_check',
    output: 'battle_script_check.stamp',
    input: [
        meson.global_source_root() / 'tools/battle/check_battle_scripts.py',
        meson.global_source_root() / 'include/constants/battle.h',
        meson.global_source_root() / 'include/data/scripts/btlcmd.h',
        meson.global_source_root() / 'asm/macros/btlcmd.inc',
        meson.global_source_root() / 'generated/battle_message_tags.txt',
        meson.global_source_root() / 'res/battle/scripts/subscripts/sub_seq.order',
    ],
    depends: battle_script_archives,
    build_by_default: true,
    command: [
        find_program('python3', native: true),
        '@INPUT0@',
        '--root', meson.global_source_root(),
        battle_script_narcs,
        '--stamp', '@OUTPUT@',
    ],
)
