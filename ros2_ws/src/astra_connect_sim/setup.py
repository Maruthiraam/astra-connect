from glob import glob
import os
from setuptools import setup

package_name = "astra_connect_sim"

setup(
    name=package_name,
    version="0.2.0",
    packages=[package_name],
    data_files=[
        ("share/ament_index/resource_index/packages", ["resource/" + package_name]),
        ("share/" + package_name, ["package.xml"]),
        (os.path.join("share", package_name, "launch"), glob("launch/*.py")),
        (os.path.join("share", package_name, "urdf"), glob("urdf/*.xacro")),
        (os.path.join("share", package_name, "worlds"), glob("worlds/*.world")),
        (os.path.join("share", package_name, "rviz"), glob("rviz/*.rviz")),
    ],
    install_requires=["setuptools"],
    zip_safe=True,
    maintainer="Astra Connect",
    maintainer_email="noreply@example.com",
    description="ROS 2 Humble and Gazebo Classic 11 simulation for Astra Connect.",
    license="MIT",
    entry_points={
        "console_scripts": [
            "mission_navigator = astra_connect_sim.mission_navigator:main",
            "dashboard_bridge = astra_connect_sim.dashboard_bridge:main",
        ],
    },
)
