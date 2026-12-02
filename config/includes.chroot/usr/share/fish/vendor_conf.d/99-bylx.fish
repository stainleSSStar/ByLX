if status is-interactive
    set -g fish_color_command 22d3ee --bold
    set -g fish_color_quote fde68a
    set -g fish_color_redirection f472b6
    set -g fish_color_error fb7185 --bold
    set -g fish_color_valid_path 5eead4
    set -g fish_color_cwd 22d3ee
    set -g fish_color_cwd_root f472b6
    set -g fish_color_param 94a3b8
    set -g fish_color_comment 64748b
    set -g fish_color_selection --background=164e63
    set -g fish_color_search_match --background=164e63
    set -g fish_color_operator f472b6
    set -g fish_color_escape fde68a
    set -g fish_color_autosuggestion 64748b

    function fish_prompt
        set -l last_status $status
        set -l reset (set_color normal)
        set -l cyan (set_color 22d3ee)
        set -l magenta (set_color f472b6)
        set -l red (set_color fb7185)
        set -l marker '❯'

        if fish_is_root_user
            set marker '#'
        end

        if test $last_status -ne 0
            set cyan $red
        end

        printf '%s%s@%s%s %s%s%s %s%s%s ' \
            $magenta (prompt_login) \
            $cyan (prompt_hostname) \
            $cyan (prompt_pwd) $reset \
            $cyan $marker $reset
    end

    function fish_right_prompt
        set -l magenta (set_color f472b6)
        set -l reset (set_color normal)
        printf '%s%s%s' $magenta (date '+%H:%M') $reset
    end
end
