import os

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, IncludeLaunchDescription
from launch.conditions import IfCondition
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import Command, LaunchConfiguration
from launch_ros.actions import Node
from launch_ros.parameter_descriptions import ParameterValue


def generate_launch_description():
    pkg_share = get_package_share_directory("astra_connect_sim")
    gazebo_ros_share = get_package_share_directory("gazebo_ros")

    world = os.path.join(pkg_share, "worlds", "astra_arena.world")
    xacro_file = os.path.join(pkg_share, "urdf", "astra_bot.urdf.xacro")
    rviz_config = os.path.join(pkg_share, "rviz", "astra_connect.rviz")

    gui = LaunchConfiguration("gui")
    rviz = LaunchConfiguration("rviz")
    with_dashboard = LaunchConfiguration("with_dashboard")
    dashboard_port = LaunchConfiguration("dashboard_port")

    gzserver = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(os.path.join(gazebo_ros_share, "launch", "gzserver.launch.py")),
        launch_arguments={"world": world}.items(),
    )
    gzclient = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(os.path.join(gazebo_ros_share, "launch", "gzclient.launch.py")),
        condition=IfCondition(gui),
    )

    actions = [
        DeclareLaunchArgument("gui", default_value="true", description="Launch Gazebo Classic GUI client."),
        DeclareLaunchArgument("rviz", default_value="true", description="Launch RViz2 visualization."),
        DeclareLaunchArgument("with_dashboard", default_value="true", description="Launch dashboard bridge node."),
        DeclareLaunchArgument("dashboard_port", default_value="8770", description="Astra Connect dashboard port."),
        gzserver,
        gzclient,
    ]

    robots = [
        ("r1", "1.0", "1.0", "0.42 0.91 0.82 1.0", "Gazebo/Turquoise"),
        ("r2", "1.0", "6.0", "0.57 0.73 1.00 1.0", "Gazebo/Blue"),
    ]
    for ns, x, y, rgba, gz_color in robots:
        robot_desc = Command([
            "xacro ", xacro_file,
            " robot_name:=", ns,
            " body_color:='", rgba, "'",
            " gazebo_color:=", gz_color,
        ])
        actions.append(
            Node(
                package="robot_state_publisher",
                executable="robot_state_publisher",
                namespace=ns,
                name="robot_state_publisher",
                output="screen",
                parameters=[
                    {
                        "robot_description": ParameterValue(robot_desc, value_type=str),
                        "frame_prefix": f"{ns}/",
                        "use_sim_time": True,
                    }
                ],
            )
        )
        actions.append(
            Node(
                package="tf2_ros",
                executable="static_transform_publisher",
                name=f"map_to_{ns}_odom",
                arguments=[
                    "--x", "0", "--y", "0", "--z", "0",
                    "--roll", "0", "--pitch", "0", "--yaw", "0",
                    "--frame-id", "map",
                    "--child-frame-id", f"{ns}/odom",
                ],
                parameters=[{"use_sim_time": True}],
            )
        )
        actions.append(
            Node(
                package="gazebo_ros",
                executable="spawn_entity.py",
                name=f"spawn_{ns}",
                output="screen",
                arguments=[
                    "-entity", ns,
                    "-topic", f"/{ns}/robot_description",
                    "-x", x, "-y", y, "-z", "0.02",
                    "-robot_namespace", ns,
                ],
            )
        )

    actions.append(
        Node(
            package="astra_connect_sim",
            executable="mission_navigator",
            name="astra_mission_navigator",
            output="screen",
            parameters=[{
                "use_sim_time": True,
                "require_dashboard_heartbeat": ParameterValue(with_dashboard, value_type=bool),
            }],
        )
    )
    actions.append(
        Node(
            package="astra_connect_sim",
            executable="dashboard_bridge",
            name="astra_dashboard_bridge",
            output="screen",
            condition=IfCondition(with_dashboard),
            parameters=[{"dashboard_port": dashboard_port}],
        )
    )
    actions.append(
        Node(
            package="rviz2",
            executable="rviz2",
            name="rviz2",
            output="screen",
            condition=IfCondition(rviz),
            arguments=["-d", rviz_config],
            parameters=[{"use_sim_time": True}],
        )
    )
    return LaunchDescription(actions)
