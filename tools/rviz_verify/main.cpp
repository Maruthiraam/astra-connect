// Opt-in runtime evidence: inspect live RViz properties, not merely ROS logs.
#include <QApplication>
#include <QCryptographicHash>
#include <QFile>
#include <QFileInfo>
#include <QImage>
#include <QTimer>

#include <rclcpp/rclcpp.hpp>
#include <rviz_common/display_group.hpp>
#include <rviz_common/properties/status_property.hpp>
#include <rviz_common/ros_integration/ros_node_abstraction.hpp>
#include <rviz_common/visualization_frame.hpp>
#include <rviz_common/visualization_manager.hpp>
#include <rviz_rendering/render_window.hpp>

#include <chrono>
#include <iostream>
#include <map>
#include <set>
#include <stdexcept>
#include <string>

using Property = rviz_common::properties::Property;
using Status = rviz_common::properties::StatusProperty;

struct ModelEvidence
{
  int statuses = 0;
  int non_ok = 0;
  int links = 0;
  bool enabled = false;
};

Property * childNamed(Property * property, const QString & name)
{
  for (int i = 0; i < property->numChildren(); ++i) {
    auto * child = property->childAt(i);
    if (child && child->getName() == name) {
      return child;
    }
  }
  return nullptr;
}

void reportTree(
  Property * property, const QString & parent, std::map<std::string, ModelEvidence> & models,
  int & errors, const std::string & model = "", bool in_links = false)
{
  if (!property) {
    return;
  }
  const QString path = parent.isEmpty() ? property->getName() :
    parent + "/" + property->getName();
  std::string current_model = model;
  if (auto * display = dynamic_cast<rviz_common::Display *>(property)) {
    const auto name = display->getNameStd();
    std::cout << "DISPLAY " << path.toStdString()
              << " enabled=" << display->isEnabled() << '\n';
    if (name == "R1 Model" || name == "R2 Model") {
      current_model = name;
      models[name].enabled = display->isEnabled();
    }
  }
  if (auto * status = dynamic_cast<Status *>(property)) {
    const auto level = status->getLevel();
    std::cout << "STATUS " << path.toStdString() << " level="
              << Status::statusWord(level).toStdString() << " value="
              << status->getValue().toString().toStdString() << std::endl;
    errors += level == Status::Error;
    if (!current_model.empty()) {
      ++models[current_model].statuses;
      models[current_model].non_ok += level != Status::Ok;
    }
  }
  const bool links = in_links || (!current_model.empty() && property->getName() == "Links");
  if (links) {
    std::cout << "LINK_PROPERTY " << path.toStdString() << " value="
              << property->getValue().toString().toStdString() << '\n';
    if (childNamed(property, "Position") && childNamed(property, "Orientation")) {
      ++models[current_model].links;
    }
  }
  for (int i = 0; i < property->numChildren(); ++i) {
    reportTree(property->childAt(i), path, models, errors, current_model, links);
  }
}

int main(int argc, char ** argv)
{
  if (argc < 3 || argc > 4) {
    std::cerr << "Usage: astra_rviz_verify CONFIG.rviz OUTPUT.png [WAIT_SECONDS=15]\n";
    return 2;
  }
  try {
    const QString config = QFileInfo(argv[1]).absoluteFilePath();
    const QString png = QFileInfo(argv[2]).absoluteFilePath();
    const std::string wait_argument = argc == 4 ? argv[3] : "15";
    size_t parsed = 0;
    const int wait_seconds = std::stoi(wait_argument, &parsed);
    if (parsed != wait_argument.size() || wait_seconds < 1 || wait_seconds > 120) {
      throw std::runtime_error("WAIT_SECONDS must be an integer from 1 to 120");
    }
    QFile config_file(config);
    if (!config_file.open(QIODevice::ReadOnly)) {
      throw std::runtime_error("Cannot read RViz config");
    }
    if (QFileInfo::exists(png) || !png.endsWith(".png")) {
      throw std::runtime_error("OUTPUT must be a new .png path (will not overwrite)");
    }
    const auto digest = QCryptographicHash::hash(config_file.readAll(), QCryptographicHash::Sha256);
    std::cout << "CONFIG " << config.toStdString() << " sha256="
              << digest.toHex().toStdString() << '\n';
    std::cout << "ENV ROS_DOMAIN_ID=" << qgetenv("ROS_DOMAIN_ID").constData()
              << " DISPLAY=" << qgetenv("DISPLAY").constData() << '\n';
    rclcpp::init(0, nullptr);
    QApplication app(argc, argv);
    app.setQuitOnLastWindowClosed(false);
    auto node = std::make_shared<rviz_common::ros_integration::RosNodeAbstraction>(
      "astra_rviz_verify");
    auto raw_node = node->get_raw_node();
    if (!raw_node->has_parameter("use_sim_time")) {
      raw_node->declare_parameter("use_sim_time", true);
    }
    const auto parameter_result = raw_node->set_parameter(rclcpp::Parameter("use_sim_time", true));
    if (!parameter_result.successful) {
      throw std::runtime_error("Cannot set use_sim_time: " + parameter_result.reason);
    }
    rviz_common::VisualizationFrame frame(node);
    frame.setApp(&app);
    frame.setSplashPath("");
    frame.initialize(node, config);
    frame.setWindowTitle("Astra RViz runtime verification (isolated evidence window)");
    frame.resize(1280, 900);
    frame.show();
    std::cout << "WAIT seconds=" << wait_seconds << " use_sim_time="
              << raw_node->get_parameter("use_sim_time").as_bool() << std::endl;
    // VisualizationManager owns ROS spinning. Do not add this node to another executor.
    const auto start = std::chrono::steady_clock::now();
    QTimer::singleShot(wait_seconds * 1000, &app, [&]() {
      int result = 1;
      try {
        const double elapsed = std::chrono::duration<double>(
          std::chrono::steady_clock::now() - start).count();
        std::cout << "SNAPSHOT elapsed_wall_seconds=" << elapsed
                  << " ros_time_seconds=" << raw_node->now().seconds() << '\n';
        std::map<std::string, ModelEvidence> models;
        int errors = 0;
        reportTree(frame.getManager()->getRootDisplayGroup(), "", models, errors);
        bool ok = errors == 0 && raw_node->now().nanoseconds() > 0;
        for (const std::string name : {"R1 Model", "R2 Model"}) {
          const auto & evidence = models[name];
          const bool model_ok = evidence.enabled && evidence.statuses > 0 &&
            evidence.non_ok == 0 && evidence.links > 0;
          ok = ok && model_ok;
          std::cout << "MODEL_RESULT name=\"" << name << "\" enabled=" << evidence.enabled
                    << " statuses=" << evidence.statuses << " non_ok=" << evidence.non_ok
                    << " links=" << evidence.links << " result=" << (model_ok ? "PASS" : "FAIL")
                    << std::endl;
        }
        // Read only our Ogre render target, never an X11 root/desktop screenshot.
        auto * render_window = frame.getRenderWindow();
        render_window->renderNow();
        render_window->captureScreenShot(png.toStdString());
        const QImage image(png);
        std::set<QRgb> colors;
        if (!image.isNull()) {
          for (int y = 0; y < image.height(); y += 8) {
            for (int x = 0; x < image.width(); x += 8) {
              colors.insert(image.pixel(x, y));
            }
          }
        }
        const bool image_ok = !image.isNull() && image.width() >= 100 &&
          image.height() >= 100 && colors.size() > 8;
        ok = ok && image_ok;
        std::cout << "RENDER png=" << png.toStdString() << " width=" << image.width()
                  << " height=" << image.height() << " sampled_colors=" << colors.size()
                  << " result=" << (image_ok ? "PASS" : "FAIL") << '\n';
        std::cout << "RESULT " << (ok ? "PASS" : "FAIL") << " display_errors=" << errors
                  << std::endl;
        result = ok ? 0 : 1;
      } catch (const std::exception & error) {
        std::cerr << "RESULT FAIL exception=" << error.what() << std::endl;
      }
      app.exit(result);
    });
    const int result = app.exec();
    // Do not close via the UI: that can ask to save the user's display config.
    frame.hide();
    rclcpp::shutdown();
    return result;
  } catch (const std::exception & error) {
    std::cerr << "RESULT FAIL exception=" << error.what() << std::endl;
    if (rclcpp::ok()) {
      rclcpp::shutdown();
    }
    return 2;
  }
}
