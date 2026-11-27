import pytest
from app.agent.tools.diff_parser import DiffError, parse_diff


def test_new_file_and_ranges():
    files = parse_diff(
        "diff --git a/a.py b/a.py\nnew file mode 100644\n"
        "--- /dev/null\n+++ b/a.py\n@@ -0,0 +1,2 @@\n+one\n+two\n"
    )
    assert files[0].old_path is None
    assert files[0].added_lines == {1, 2}
    assert files[0].changed_ranges == [[1, 2]]


def test_line_mapping_multiple_hunks():
    file = parse_diff(
        "diff --git a/a.py b/a.py\n--- a/a.py\n+++ b/a.py\n"
        "@@ -10,3 +10,4 @@\n same\n-old\n+new\n+extra\n last\n"
        "@@ -30 +31 @@\n-before\n+after\n"
    )[0]
    assert file.added_lines == {11, 12, 31}
    assert file.lines[1].old_line == 11 and file.lines[1].new_line is None
    assert file.changed_ranges == [[11, 12], [31, 31]]


def test_rename_deletion_binary_and_spaces():
    files = parse_diff(
        "diff --git a/old name.py b/new name.py\n"
        "similarity index 100%\nrename from old name.py\nrename to new name.py\n"
        "diff --git a/deleted.py b/deleted.py\ndeleted file mode 100644\n"
        "--- a/deleted.py\n+++ /dev/null\n@@ -1 +0,0 @@\n-gone\n"
        "diff --git a/logo.png b/logo.png\nBinary files a/logo.png and b/logo.png differ\n"
    )
    assert files[0].old_path == "old name.py"
    assert files[0].file_path == "new name.py"
    assert files[1].deleted and not files[1].added_lines
    assert files[2].binary


def test_header_like_source_no_newline_and_quoted_paths():
    file = parse_diff(
        'diff --git "a/a b.py" "b/a b.py"\n--- "a/a b.py"\n+++ "b/a b.py"\n'
        "@@ -1 +1 @@\n---- source\n++++ source\n\\ No newline at end of file\n"
    )[0]
    assert file.file_path == "a b.py"
    assert file.new_lines()[1] == "+++ source"


@pytest.mark.parametrize(
    "diff",
    [
        "",
        "not a diff",
        "diff --git a/../bad b/../bad\n",
        "diff --git a/a b/a\n--- a/a\n+++ b/a\n@@ -1 +1,2 @@\n-old\n+new\n",
        "diff --git a/a b/a\n--- a/a\n+++ b/a\n@@ -1 +1 @@\n-old\n+new\n+extra\n",
        "diff --git a/a b/a\n--- a/a\n+++ b/a\n@@ -0 +0 @@\n-old\n+new\n",
        "diff --git a/a b/a\n@@ -1 +1 @@\n-old\n+new\n",
    ],
)
def test_malformed_rejected(diff):
    with pytest.raises(DiffError):
        parse_diff(diff)


def test_overlap_and_file_limits():
    diff = "diff --git a/a b/a\n--- a/a\n+++ b/a\n@@ -1 +1 @@\n-x\n+y\n"
    with pytest.raises(DiffError):
        parse_diff(diff + "@@ -1 +1 @@\n-x\n+y\n")
    with pytest.raises(DiffError):
        parse_diff(diff + diff.replace("a/a", "a/b").replace("b/a", "b/b"), max_files=1)
