from lineos_installer.engine.packages import (
    BASE_PACKAGES,
    graphics_names,
    graphics_packages,
    gpu_vendors,
    package_list,
)

# Dual-GPU laptop: Intel integrated plus NVIDIA discrete, plus a USB controller that must be ignored.
DUAL_GPU = """00:02.0 VGA compatible controller [0300]: Intel Corporation 2nd Generation Core Processor Family Integrated Graphics Controller [8086:0116] (rev 09)
01:00.0 3D controller [0302]: NVIDIA Corporation GK208M [GeForce GT 710M] [10de:1294] (rev a1)
00:14.0 USB controller [0c03]: Intel Corporation 7 Series/C216 Chipset Family USB xHCI [8086:1e31] (rev 04)
"""

AMD_GPU = "06:00.0 VGA compatible controller [0300]: Advanced Micro Devices, Inc. [AMD/ATI] Picasso [1002:15d8] (rev c1)\n"

VIRTUALBOX_GPU = "00:02.0 VGA compatible controller [0300]: InnoTek Systemberatung GmbH VirtualBox Graphics Adapter [80ee:beef]\n"


def test_dual_gpu_finds_both_vendors_and_ignores_usb():
    assert gpu_vendors(DUAL_GPU) == ["8086", "10de"]
    assert graphics_names(DUAL_GPU) == ["Intel", "NVIDIA"]


def test_dual_gpu_packages_are_merged_without_repeats():
    pkgs = graphics_packages(DUAL_GPU)
    assert pkgs.count("mesa") == 1
    assert "vulkan-intel" in pkgs
    assert "vulkan-radeon" not in pkgs


def test_amd_gets_radeon_vulkan():
    assert graphics_packages(AMD_GPU) == ["mesa", "vulkan-radeon"]


def test_virtual_display_adds_no_graphics_packages():
    assert graphics_packages(VIRTUALBOX_GPU) == []


def test_no_pci_text_adds_nothing():
    assert graphics_packages("") == []


def test_package_list_includes_graphics_and_keeps_base(tmp_path):
    cpu = tmp_path / "cpuinfo"
    cpu.write_text("vendor_id : GenuineIntel\n", encoding="utf-8")
    pkgs = package_list(cpu, root_fs="btrfs", lspci_text=DUAL_GPU)
    assert all(p in pkgs for p in BASE_PACKAGES)
    assert "intel-ucode" in pkgs
    assert "vulkan-intel" in pkgs
    assert len(pkgs) == len(set(pkgs))
