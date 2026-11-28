#include <Python.h>
#include <numpy/arrayobject.h>
#include <iostream>

int main(int argc, char *argv[]) {
    // Initialize the Python interpreter
    Py_Initialize();

    // Initialize NumPy C API
    import_array(); // macro expands to a function call that returns NULL on failure

    // Create a 1D NumPy array of doubles with 5 elements
    npy_intp dims[1] = {5};
    // Allocate the array (data will be zero-initialized)
    PyObject *array = PyArray_SimpleNew(1, dims, NPY_DOUBLE);
    if (!array) {
        std::cerr << "Failed to create NumPy array" << std::endl;
        Py_Finalize();
        return 1;
    }

    // Fill the array with some values
    double *data = static_cast<double*>(PyArray_DATA((PyArrayObject*)array));
    for (npy_intp i = 0; i < dims[0]; ++i) {
        data[i] = static_cast<double>(i) * 1.1; // example values
    }

    // Print the array using NumPy's __repr__
    PyObject *repr = PyObject_Repr(array);
    if (repr) {
        const char *str = PyUnicode_AsUTF8(repr);
        std::cout << "Created NumPy array: " << str << std::endl;
        Py_DECREF(repr);
    }

    // Clean up
    Py_DECREF(array);
    Py_Finalize();
    return 0;
}
