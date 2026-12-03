# Builds the BodypadInput probe against a patched chiaki-ng tree (see ../apply.sh).
# cmake -S adapters/chiaki-ng/test -B build -DCHIAKI_SRC=/path/to/chiaki-ng
cmake_minimum_required(VERSION 3.16)
project(bodypad_input_probe CXX C)
set(CMAKE_CXX_STANDARD 17)
set(CMAKE_AUTOMOC ON)
find_package(Qt6 REQUIRED COMPONENTS Core Network)
set(CHIAKI_SRC "" CACHE PATH "patched chiaki-ng checkout")
add_executable(bodypad_input_probe
	bodypad_input_probe.cpp
	${CHIAKI_SRC}/gui/src/bodypadinput.cpp
	${CHIAKI_SRC}/gui/include/bodypadinput.h
	${CHIAKI_SRC}/lib/src/controller.c)
target_include_directories(bodypad_input_probe PRIVATE ${CHIAKI_SRC}/gui/include ${CHIAKI_SRC}/gui/src ${CHIAKI_SRC}/lib/include)
target_link_libraries(bodypad_input_probe Qt6::Core Qt6::Network)
