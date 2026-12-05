# ByLX interactive shell configuration (loaded for every user).
# Palette: cyan #22D3EE, magenta #F472B6, green #4ADE80.

if status is-interactive
    set -g fish_color_command 22d3ee --bold
    set -g fish_color_quote fde68a
    set -g fish_color_redirection f472b6
    set -g fish_color_error fb7185 --bold
    set -g fish_color_valid_path 4ade80
    set -g fish_color_cwd 22d3ee
    set -g fish_color_cwd_root f472b6
    set -g fish_color_param 94a3b8
    set -g fish_color_comment 64748b
    set -g fish_color_selection --background=164e63
    set -g fish_color_search_match --background=164e63
    set -g fish_color_operator 4ade80
    set -g fish_color_escape fde68a
    set -g fish_color_autosuggestion 64748b
    set -g fish_color_end f472b6

    function fish_prompt
        set -l last_status $status
        set -l reset (set_color normal)
        set -l cyan (set_color 22d3ee)
        set -l magenta (set_color f472b6)
        set -l green (set_color 4ade80)
        set -l red (set_color fb7185)
        set -l marker '❯'

        if fish_is_root_user
            set marker '#'
        end

        if test $last_status -ne 0
            set cyan $red
            set green $red
        end

        printf '%s%s@%s%s %s%s%s %s%s%s ' \
            $magenta (prompt_login) \
            $cyan (prompt_hostname) \
            $green (prompt_pwd) $reset \
            $cyan $marker $reset
    end

    function fish_right_prompt
        set -l green (set_color 4ade80)
        set -l reset (set_color normal)
        printf '%s%s%s' $green (date '+%H:%M') $reset
    end

    # Midnight Commander ships no fish wrapper; keep the exit directory.
    function mc --description 'Midnight Commander that restores the working directory'
        set -l pwd_file (mktemp -t mc.pwd.XXXXXX)
        command mc -P $pwd_file $argv
        if test -r $pwd_file
            set -l new_pwd (cat $pwd_file)
            if test -n "$new_pwd" -a "$new_pwd" != "$PWD" -a -d "$new_pwd"
                cd $new_pwd
            end
        end
        rm -f $pwd_file
    end

    # Show the ByLX system summary once per shell tree, not in nested shells.
    if command -q fastfetch; and not set -q BYLX_FASTFETCH_SHOWN
        set -gx BYLX_FASTFETCH_SHOWN 1
        fastfetch --config /usr/share/bylx/fastfetch/config.jsonc
    end
end
